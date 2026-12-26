// Aggregate WIP occupancy, not individual serialized bottle tracking.
(function(root) {
  function project(p) {
    const names=['INFEED','FILLING','CAPPING','QC','PACKING'];
    const x=[-10,-4,0.5,5.5,10];
    if(p.data_quality!=='GOOD'||p.routing_version!=='PET-5ST-V1'||!Array.isArray(p.stations)||!Array.isArray(p.buffers)) return [];
    const tokens=[];
    names.forEach((name,i)=>{
      const s=p.stations.find(s=>s.station===name);
      if(s?.busy) tokens.push({x:x[i],fill:i>1?1:i===1?s.progress:0,cap:i>2});
      if(i<4) for(let n=0;n<p.buffers[i];n++) tokens.push({x:x[i]+(x[i+1]-x[i])*(n+1)/9,fill:i>=1?1:0,cap:i>=2});
    });
    return tokens.length===p.wip_count?tokens:[];
  }
  root.projectTwinWip=project;
  if(typeof module!=='undefined') module.exports=project;
})(typeof window==='undefined'?globalThis:window);
