"""MQTT / OPC UA adapters around a checkpointed, deterministic process model."""
import asyncio
import json
import logging
import os
import threading
import time
import uuid
import sys
sys.path.insert(0,os.path.dirname(os.path.dirname(__file__)))
from common import wire
from process import Process
import paho.mqtt.client as mqtt

log = logging.getLogger('simulator')
logging.basicConfig(level=logging.INFO)
TOPIC = os.getenv('UNS_TOPIC','enterprise/plant1/area1/line1/machine1')


class BottlingLineSimulator(Process):
    def __init__(self):
        super().__init__(os.getenv('SIM_CHECKPOINT','/app/simulator_checkpoint.json'),int(os.getenv('SIM_SEED','42')))
        self_client = mqtt.Client(client_id=os.getenv('MQTT_CLIENT_ID','PLC_Line1_Simulator'))
        # Network adapters are kept outside checkpoint serialization.
        self.__dict__['_client'] = self_client
        self_client.on_connect = self.on_connect
        self_client.on_message = self.on_message
        self_client.will_set(TOPIC+'/availability',json.dumps({'online':False}),qos=1,retain=True)

    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            client.subscribe(TOPIC+'/control',qos=1)
            client.subscribe(TOPIC+'/query',qos=1)
            client.publish(TOPIC+'/availability',json.dumps({'online':True}),qos=1,retain=True)

    def on_message(self, client, userdata, msg):
        try:
            if msg.retain:
                log.warning('Ignoring retained control message')
                return
            payload = json.loads(msg.payload.decode('utf-8'))
            if not wire.verify(payload,msg.topic):
                raise ValueError('Invalid MQTT signature')
            if msg.topic == TOPIC+'/query':
                with self.lock:
                    if payload.get('expected_epoch') != self.journal_epoch or payload.get('expires_at',0)<time.time():
                        return
                    self.save()
                    cached = self.command_results.get(payload.get('command_id'))
                    reply = {'request_id':payload.get('request_id'),'command_id':payload.get('command_id'),
                             'journal_epoch':self.journal_epoch,'result':cached,'absent':cached is None}
                client.publish(TOPIC+'/reconciliation',json.dumps(wire.sign(reply,TOPIC+'/reconciliation')),qos=1)
                return
            if not payload.get('expected_epoch') or type(payload.get('command_sequence')) is not int:
                raise ValueError('Missing G2 command envelope')
            result = self.command(payload,time.time())
            client.publish(TOPIC+'/ack',json.dumps(wire.sign(result,TOPIC+'/ack')),qos=1)
            client.publish(TOPIC+'/status',json.dumps(wire.sign(self.snapshot(),TOPIC+'/status')),qos=1,retain=True)
        except Exception:
            log.exception('Command rejected')

    async def opcua(self):
        from asyncua import Server
        server = Server()
        await server.init()
        server.set_endpoint(f"opc.tcp://0.0.0.0:{os.getenv('OPC_PORT','4841')}/freeopcua/server/")
        ns = await server.register_namespace('http://smartfactory.iot/line1/')
        obj = await server.nodes.objects.add_object(ns,'PackagingLine1')
        mapping = {'Status':'state','StatusCode':'state_code','GoodCount':'good_count','ScrapCount':'scrap_count',
                   'Temperature':'temperature','Pressure':'pressure','MotorSpeed':'motor_speed','TankLevel':'tank_level'}
        snapshot = self.snapshot()
        nodes = {key:await obj.add_variable(ns,key,snapshot[field]) for key,field in mapping.items()}
        command = await obj.add_variable(ns,'Command','')
        command_result = await obj.add_variable(ns,'CommandResult','')
        # Explicit read-only speed until a versioned recipe/changeover workflow exists.
        speed = await obj.add_variable(ns,'SpeedSetpoint',self.recipe_speed_rpm)
        async with server:
            while True:
                snapshot = self.snapshot()
                for name,field in mapping.items():
                    await nodes[name].write_value(snapshot[field])
                await speed.write_value(float(self.recipe_speed_rpm))
                await command_result.write_value('READ_ONLY: use authenticated MES command gateway')
                await asyncio.sleep(0.5)

    def historian(self):
        try:
            from influxdb_client import InfluxDBClient, Point
            from influxdb_client.client.write_api import SYNCHRONOUS
            with InfluxDBClient(url=os.getenv('INFLUX_URL','http://localhost:8086'),
                 token=os.getenv('INFLUX_TOKEN','my-super-secret-admin-token-1234567890'),
                 org=os.getenv('INFLUX_ORG','industrial_org'),timeout=2000) as client:
                writer = client.write_api(write_options=SYNCHRONOUS)
                while True:
                    try:
                        p = self.snapshot()
                        point = Point('telemetry').tag('line','line1').tag('machine','machine1')
                        for field in ('temperature','pressure','tank_level','motor_speed','vibration','energy_kw'):
                            point = point.field(field,float(p[field]))
                        counts = Point('production').tag('line','line1').tag('order_id',p['order_id'] or 'NONE').tag('execution_id',p['execution_id'] or 'NONE')
                        for field,value in {'good_count':p['good_count'],'scrap_count':p['scrap_count'],'total_count':p['good_count']+p['scrap_count'],'state_code':p['state_code']}.items():
                            counts = counts.field(field,int(value))
                        writer.write(bucket=os.getenv('INFLUX_BUCKET','industrial_iot'),org=os.getenv('INFLUX_ORG','industrial_org'),record=[point,counts])
                    except Exception as exc:
                        log.warning('Historian write unavailable: %s',exc)
                    time.sleep(2)
        except ImportError:
            log.warning('Historian library not installed')

    def run(self):
        wire.secret()
        self._client.connect_async(os.getenv('MQTT_BROKER','localhost'),int(os.getenv('MQTT_PORT','1883')),60)
        self._client.loop_start()
        if os.getenv('DISABLE_OPCUA') != '1':
            threading.Thread(target=lambda:asyncio.run(self.opcua()),daemon=True).start()
        if os.getenv('DISABLE_HISTORIAN') != '1':
            threading.Thread(target=self.historian,daemon=True).start()
        last = time.monotonic()
        published = last
        while True:
            stamp = time.monotonic()
            self.update(min(stamp-last,1.0))
            last = stamp
            if stamp-published >= 0.5:
                p = self.snapshot()
                self._client.publish(TOPIC+'/status',json.dumps(wire.sign(p,TOPIC+'/status')),qos=1,retain=True)
                self._client.publish(TOPIC+'/telemetry',json.dumps(p),qos=0)
                self._client.publish(TOPIC+'/production/count',json.dumps(p),qos=1,retain=True)
                published = stamp
            time.sleep(0.05)


if __name__ == '__main__':
    BottlingLineSimulator().run()
