/**
 * ==============================================================================
 * ULTRA-REALISTIC INDUSTRIAL 3D DIGITAL TWIN ENGINE (Three.js WebGL)
 * Procedural Factory Packaging Line - Fully Modeled in Pure Three.js
 * Features:
 *   - Procedural PBR Textures (Epoxy Floor, Brushed Steel, Hazard Stripes, Carton, Gauges, Labels)
 *   - Equirectangular Studio/Factory Environment Map for Realistic Metal & Glass Reflections
 *   - High-Bay Overhead LED Lighting & Volumetric Accent Spots
 *   - Industrial Monoblock Machinery:
 *       1. Rotary Infeed Unscrambler (Mâm cấp phôi xoay ly tâm)
 *       2. Rotary Liquid Filling Monoblock (Chiết rót 6 vòi lặn, bồn inox 316L, ống tri-clamp, áp kế)
 *       3. Rotary Capping Carousel (Tháp đóng nắp, phễu rung xoắn ốc cấp nắp)
 *       4. High-Speed Vision QC Tunnel (Camera công nghiệp, đèn vòng strobe, tia laser, tay gạt phế phẩm)
 *       5. Cartesian Case Packer & Palletizer (Robot nhôm định hình gắp chai vào thùng carton)
 *   - Factory Infrastructure (Hàng rào an toàn OSHA, tủ điện Rittal với màn hình HMI cập nhật Live, vì kèo thép)
 *   - Rock-Solid 60 FPS Single-Pass Performance
 *   - Support for Custom CAD (.glb/.gltf) Drag & Drop
 * ==============================================================================
 */

class Factory3DDigitalTwin {
  constructor(containerId) {
    this.container = document.getElementById(containerId);
    if (!this.container) {
      console.error(`[DigitalTwin3D] Container #${containerId} not found!`);
      return;
    }

    this.scene = null;
    this.camera = null;
    this.renderer = null;
    this.controls = null;
    this.animationFrameId = null;

    // Line components & animated assemblies
    this.rollers = [];
    this.bottles = [];
    this.stations = {};
    this.andonLights = {};
    this.alarmLight = null;
    this.qcLaser = null;
    this.qcStrobeLight = null;
    this.liquidTankMesh = null;
    this.sightGlassLevel = null;
    this.fillerCarrousel = null;
    this.fillerPistons = [];
    this.liquidStreams = [];
    this.capperCarrousel = null;
    this.capperSpindles = [];
    this.rejectPusher = null;
    this.rejectPusherPiston = null;
    this.pusherExtended = false;
    this.robotGantry = null;
    this.robotGantryHead = null;
    this.customModelGroup = null;
    this.infeedDisc = null;

    // Live Dynamic HMI Screen on Control Cabinet
    this.hmiCanvas = null;
    this.hmiCtx = null;
    this.hmiTexture = null;
    this.lastHmiRender = 0;

    // Shared Geometries & PBR Materials
    this.sharedGeos = {};
    this.sharedMats = {};
    this.proceduralTextures = {};

    // Simulation state
    this.isRunning = false;
    this.lineSpeed = 0; // RPM / BPM
    this.currentMachineState = "IDLE";
    this.tankLevel = 85.0; // %
    this.orderId = "WO-2026-001";
    this.goodCount = 0;
    this.scrapCount = 0;
    this.clock = new THREE.Clock();

    // Raycaster for click inspection
    this.raycaster = new THREE.Raycaster();
    this.mouse = new THREE.Vector2();
    this.interactiveObjects = [];

    this.init();
  }

  init() {
    const width = this.container.clientWidth || 800;
    const height = this.container.clientHeight || 480;

    // 1. Scene & Atmospheric Factory Fog (Matte Carbon Industrial Floor)
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x161616);
    this.scene.fog = new THREE.FogExp2(0x161616, 0.014);

    // 2. Camera Setup (Optimized Industrial Isometric Perspective)
    this.camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 140);
    this.camera.position.set(0, 10.5, 19.5);

    // 3. Renderer with PBR Tonemapping & Soft Shadows
    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      powerPreference: "high-performance"
    });
    this.renderer.setSize(width, height);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.15;
    this.container.appendChild(this.renderer.domElement);

    // 4. Orbit Controls (Smooth inspection)
    if (typeof THREE.OrbitControls !== 'undefined') {
      this.controls = new THREE.OrbitControls(this.camera, this.renderer.domElement);
      this.controls.enableDamping = true;
      this.controls.dampingFactor = 0.07;
      this.controls.maxPolarAngle = Math.PI / 2 - 0.03; // Prevent dipping below floor
      this.controls.minDistance = 2.5;
      this.controls.maxDistance = 45;
      this.controls.target.set(0, 1.8, 0);
    }

    // 5. Build Procedural Textures & Environment Reflection Map
    this.generateProceduralTextures();

    // 6. Pre-allocate Shared High-Grade PBR Materials
    this.initSharedResources();

    // 7. Multi-source Industrial Lighting Setup
    this.setupLighting();

    // 8. Construct Factory Shell & Machinery
    this.buildFactoryArchitecture();
    this.buildConveyorSystem();
    this.buildStation1Infeed();
    this.buildStation2FillingMonoblock();
    this.buildStation3CappingTower();
    this.buildStation4VisionQC();
    this.buildStation5CasePacker();
    this.buildSafetyEnclosure();
    this.buildElectricalCabinet();
    this.buildAndonTower();

    // 9. Populate Bottle Pool
    this.initBottlePool();

    // Event Listeners
    window.addEventListener('resize', () => this.onWindowResize());
    this.renderer.domElement.addEventListener('click', (e) => this.onCanvasClick(e));

    // Start 60 FPS Render Loop
    this.animate();
    console.log("[DigitalTwin3D] Realistic Procedural Factory Digital Twin Initialized Successfully.");
  }

  // ==============================================================================
  // PROCEDURAL PBR TEXTURES (ZERO EXTERNAL FILES, INSTANT LOAD, 100% OFFLINE)
  // ==============================================================================

  generateProceduralTextures() {
    // A. Factory Environment Reflection Map (Simulates High-Bay Ceiling Lights)
    this.proceduralTextures.envMap = this.createFactoryEnvMap();
    this.scene.environment = this.proceduralTextures.envMap;

    // B. Industrial Epoxy Floor with Grid, Work Zones & Stencils
    this.proceduralTextures.floor = this.createFloorTexture();

    // C. OSHA 45-degree Yellow/Black Hazard Caution Stripes
    this.proceduralTextures.hazard = this.createHazardStripeTexture();

    // D. Realistic Aqua Pure Beverage Bottle Label
    this.proceduralTextures.bottleLabel = this.createBottleLabelTexture();

    // E. Corrugated Kraft Cardboard Carton Packaging Texture
    this.proceduralTextures.carton = this.createCartonTexture();

    // F. Analog Pressure Dial Face (0-10 Bar with Red Warning Sector)
    this.proceduralTextures.pressureGauge = this.createPressureGaugeTexture();

    // G. Dynamic Live HMI Canvas
    this.proceduralTextures.hmi = this.createHmiCanvasTexture();
  }

  createFactoryEnvMap() {
    const canvas = document.createElement('canvas');
    canvas.width = 1024;
    canvas.height = 512;
    const ctx = canvas.getContext('2d');

    // Industrial interior ceiling gradient (Neutral Charcoal Studio)
    const grad = ctx.createLinearGradient(0, 0, 0, 512);
    grad.addColorStop(0, '#1c1c1a');     // Ceiling
    grad.addColorStop(0.48, '#2d2d2a');  // Horizon
    grad.addColorStop(0.52, '#1a1a18');  // Floor level
    grad.addColorStop(1, '#111110');     // Deep floor
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 1024, 512);

    // Glowing rectangular high-bay LED strip lights on ceiling
    ctx.fillStyle = '#ffffff';
    for (let x = 80; x < 960; x += 160) {
      ctx.fillRect(x, 35, 95, 22);
      ctx.fillRect(x + 20, 110, 85, 18);
    }
    // Soft glow halo around lights for realistic metallic specular bloom
    ctx.fillStyle = 'rgba(255, 255, 255, 0.16)';
    for (let x = 60; x < 980; x += 160) {
      ctx.fillRect(x - 20, 20, 135, 52);
    }

    const texture = new THREE.CanvasTexture(canvas);
    texture.mapping = THREE.EquirectangularReflectionMapping;
    return texture;
  }

  createFloorTexture() {
    const canvas = document.createElement('canvas');
    canvas.width = 1024;
    canvas.height = 1024;
    const ctx = canvas.getContext('2d');

    // Dark carbon polished epoxy foundation
    ctx.fillStyle = '#181817';
    ctx.fillRect(0, 0, 1024, 1024);

    // Tile seams & expansion joints
    ctx.strokeStyle = '#292927';
    ctx.lineWidth = 3;
    const tileSize = 128;
    for (let x = 0; x <= 1024; x += tileSize) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, 1024);
      ctx.stroke();
    }
    for (let y = 0; y <= 1024; y += tileSize) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(1024, y);
      ctx.stroke();
    }

    // Safety boundary line (Signal Orange)
    ctx.strokeStyle = '#ea580c';
    ctx.lineWidth = 14;
    ctx.strokeRect(50, 50, 924, 924);

    // Inner dashed guide line
    ctx.setLineDash([20, 15]);
    ctx.lineWidth = 5;
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.55)';
    ctx.strokeRect(80, 80, 864, 864);
    ctx.setLineDash([]);

    // Stencil text on epoxy floor
    ctx.fillStyle = 'rgba(234, 88, 12, 0.82)';
    ctx.font = 'bold 30px sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('KHU VỰC AN TOÀN - DÂY CHUYỀN ĐÓNG CHAI 01', 512, 140);
    ctx.fillText('LỐI ĐI VẬN HÀNH & XE NÂNG - GIỮ THÔNG THOÁNG', 512, 900);

    const texture = new THREE.CanvasTexture(canvas);
    texture.wrapS = THREE.RepeatWrapping;
    texture.wrapT = THREE.RepeatWrapping;
    texture.repeat.set(2, 2);
    return texture;
  }

  createHazardStripeTexture() {
    const canvas = document.createElement('canvas');
    canvas.width = 128;
    canvas.height = 128;
    const ctx = canvas.getContext('2d');

    ctx.fillStyle = '#ea580c'; // Signal Orange
    ctx.fillRect(0, 0, 128, 128);

    ctx.fillStyle = '#111111'; // Matte Black
    ctx.beginPath();
    for (let i = -128; i < 256; i += 32) {
      ctx.moveTo(i, 0);
      ctx.lineTo(i + 32, 0);
      ctx.lineTo(i + 32 + 128, 128);
      ctx.lineTo(i + 128, 128);
      ctx.closePath();
    }
    ctx.fill();

    const texture = new THREE.CanvasTexture(canvas);
    texture.wrapS = THREE.RepeatWrapping;
    texture.wrapT = THREE.RepeatWrapping;
    texture.repeat.set(8, 1);
    return texture;
  }

  createBottleLabelTexture() {
    const canvas = document.createElement('canvas');
    canvas.width = 512;
    canvas.height = 256;
    const ctx = canvas.getContext('2d');

    // Fresh Aqua Gradient
    const grad = ctx.createLinearGradient(0, 0, 512, 0);
    grad.addColorStop(0, '#0284c7');
    grad.addColorStop(0.5, '#38bdf8');
    grad.addColorStop(1, '#0369a1');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 512, 256);

    // White circle emblem
    ctx.fillStyle = '#ffffff';
    ctx.beginPath();
    ctx.arc(256, 115, 80, 0, Math.PI * 2);
    ctx.fill();

    // Brand Name
    ctx.fillStyle = '#0369a1';
    ctx.font = 'bold 30px "Plus Jakarta Sans", sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('SUỐI NGUỒN', 256, 110);
    ctx.font = 'bold 17px sans-serif';
    ctx.fillStyle = '#0284c7';
    ctx.fillText('NƯỚC KHOÁNG 500ml', 256, 140);

    // Barcode on right
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(395, 45, 95, 166);
    ctx.fillStyle = '#000000';
    for (let x = 405; x < 480; x += 4) {
      if (Math.sin(x * 13) > -0.2) {
        ctx.fillRect(x, 55, 2.5, 130);
      }
    }
    ctx.font = '10px monospace';
    ctx.fillText('893456789012', 442, 198);

    // Technical specs on left
    ctx.fillStyle = '#ffffff';
    ctx.font = '12px monospace';
    ctx.textAlign = 'left';
    ctx.fillText('ĐỘ pH 7.8 | KHOÁNG 120', 25, 80);
    ctx.fillText('TCVN / ĐẠT CHUẨN', 25, 105);
    ctx.fillText('LÔ: 2026-01', 25, 130);

    return new THREE.CanvasTexture(canvas);
  }

  createCartonTexture() {
    const canvas = document.createElement('canvas');
    canvas.width = 512;
    canvas.height = 512;
    const ctx = canvas.getContext('2d');

    // Kraft corrugated cardboard
    ctx.fillStyle = '#b48a58';
    ctx.fillRect(0, 0, 512, 512);

    // Packaging tape across top & bottom seams
    ctx.fillStyle = '#c9a36d';
    ctx.fillRect(0, 235, 512, 42);
    ctx.strokeStyle = '#8d6e3f';
    ctx.lineWidth = 2;
    ctx.strokeRect(0, 235, 512, 42);

    // Branding
    ctx.fillStyle = '#261b0d';
    ctx.font = 'bold 34px "Plus Jakarta Sans", sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('NƯỚC KHOÁNG', 256, 120);
    ctx.font = 'bold 22px sans-serif';
    ctx.fillText('THÙNG 12 CHAI x 500ml', 256, 160);

    // Fragile & This Side Up symbols
    ctx.strokeStyle = '#261b0d';
    ctx.lineWidth = 4;
    // Up arrows
    ctx.beginPath();
    ctx.moveTo(80, 360); ctx.lineTo(80, 315);
    ctx.moveTo(70, 330); ctx.lineTo(80, 315); ctx.lineTo(90, 330);
    ctx.moveTo(115, 360); ctx.lineTo(115, 315);
    ctx.moveTo(105, 330); ctx.lineTo(115, 315); ctx.lineTo(125, 330);
    ctx.stroke();

    // Barcode box
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(340, 310, 130, 65);
    ctx.fillStyle = '#000000';
    for (let x = 350; x < 460; x += 5) {
      if (Math.sin(x * 9) > -0.2) ctx.fillRect(x, 318, 3, 48);
    }

    return new THREE.CanvasTexture(canvas);
  }

  createPressureGaugeTexture() {
    const canvas = document.createElement('canvas');
    canvas.width = 256;
    canvas.height = 256;
    const ctx = canvas.getContext('2d');

    // Dial face
    ctx.fillStyle = '#f8fafc';
    ctx.beginPath();
    ctx.arc(128, 128, 120, 0, Math.PI * 2);
    ctx.fill();
    ctx.lineWidth = 7;
    ctx.strokeStyle = '#475569';
    ctx.stroke();

    // Ticks
    ctx.translate(128, 128);
    for (let i = 0; i <= 10; i++) {
      const angle = (i / 10) * Math.PI * 1.5 - Math.PI * 1.25;
      ctx.rotate(angle);
      ctx.lineWidth = i % 2 === 0 ? 4 : 2;
      ctx.strokeStyle = i > 7 ? '#ef4444' : '#0f172a';
      ctx.beginPath();
      ctx.moveTo(0, -95);
      ctx.lineTo(0, -112);
      ctx.stroke();
      ctx.rotate(-angle);
    }

    ctx.fillStyle = '#0f172a';
    ctx.font = 'bold 24px sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('BAR', 0, -22);
    ctx.font = '15px monospace';
    ctx.fillText('0 - 10', 0, 38);

    // Needle pointer (~2.2 Bar operating pressure)
    ctx.rotate(-0.85);
    ctx.strokeStyle = '#dc2626';
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(0, 15);
    ctx.lineTo(0, -95);
    ctx.stroke();
    ctx.rotate(0.85);

    // Center pivot cap
    ctx.fillStyle = '#1e293b';
    ctx.beginPath();
    ctx.arc(0, 0, 12, 0, Math.PI * 2);
    ctx.fill();

    ctx.translate(-128, -128);
    return new THREE.CanvasTexture(canvas);
  }

  createHmiCanvasTexture() {
    const canvas = document.createElement('canvas');
    canvas.width = 512;
    canvas.height = 384;
    this.hmiCanvas = canvas;
    this.hmiCtx = canvas.getContext('2d');
    this.hmiTexture = new THREE.CanvasTexture(canvas);
    this.renderHmiScreen();
    return this.hmiTexture;
  }

  renderHmiScreen() {
    if (!this.hmiCtx) return;
    const ctx = this.hmiCtx;
    const vi = v => window.viLabel ? window.viLabel(v) : v;

    // White/Black/Orange industrial cabinet HMI
    ctx.fillStyle = '#f3f3f0';
    ctx.fillRect(0, 0, 512, 384);

    // Header Bar
    ctx.fillStyle = '#111111';
    ctx.fillRect(0, 0, 512, 52);
    ctx.fillStyle = '#ffffff';
    ctx.font = 'bold 19px "Plus Jakarta Sans", sans-serif';
    ctx.textAlign = 'left';
    ctx.fillText('MÀN HÌNH TỦ ĐIỆN DÂY CHUYỀN', 16, 33);

    // State Badge
    const isRun = this.currentMachineState === "RUNNING";
    const isFault = this.hasFault;
    ctx.fillStyle = isFault ? '#ea580c' : (isRun ? '#ea580c' : '#333333');
    ctx.fillRect(360, 10, 138, 32);
    ctx.fillStyle = '#ffffff';
    ctx.font = 'bold 13px sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText(String(vi(this.currentMachineState)).toUpperCase(), 429, 31);

    // Metric Tile 1: Speed
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(16, 68, 230, 95);
    ctx.strokeStyle = '#111111';
    ctx.lineWidth = 2;
    ctx.strokeRect(16, 68, 230, 95);
    ctx.fillStyle = '#52524e';
    ctx.font = 'bold 13px sans-serif';
    ctx.textAlign = 'left';
    ctx.fillText('TỐC ĐỘ DÂY CHUYỀN', 28, 92);
    ctx.fillStyle = '#ea580c';
    ctx.font = 'bold 30px monospace';
    ctx.fillText(`${Math.round(this.lineSpeed)} chai/p`, 28, 140);

    // Metric Tile 2: Buffer Tank
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(266, 68, 230, 95);
    ctx.strokeStyle = '#111111';
    ctx.strokeRect(266, 68, 230, 95);
    ctx.fillStyle = '#52524e';
    ctx.font = 'bold 13px sans-serif';
    ctx.fillText('MỰC BỒN DUNG DỊCH', 278, 92);
    ctx.fillStyle = '#111111';
    ctx.font = 'bold 34px monospace';
    ctx.fillText(`${Math.round(this.tankLevel)} %`, 278, 140);

    // Live Chart Waveform
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(16, 178, 480, 145);
    ctx.strokeStyle = '#d8d8d2';
    ctx.lineWidth = 1;
    ctx.strokeRect(16, 178, 480, 145);
    ctx.strokeStyle = '#ea580c';
    ctx.lineWidth = 3;
    ctx.beginPath();
    const t = performance.now() / 240;
    for (let x = 0; x < 460; x += 15) {
      const y = 250 + Math.sin((x + t) * 0.08) * (isRun ? 28 : 4);
      if (x === 0) ctx.moveTo(26 + x, y);
      else ctx.lineTo(26 + x, y);
    }
    ctx.stroke();

    // Bottom telemetry line
    ctx.fillStyle = '#111111';
    ctx.font = 'bold 13px monospace';
    ctx.textAlign = 'left';
    ctx.fillText(`LỆNH: ${this.orderId} | ĐẠT: ${this.goodCount} | LỖI: ${this.scrapCount}`, 20, 355);

    if (this.hmiTexture) this.hmiTexture.needsUpdate = true;
  }

  // ==============================================================================
  // PBR SHARED MATERIALS & GEOMETRIES
  // ==============================================================================

  initSharedResources() {
    // 1. Stainless Steel 316L (High specular reflection of factory environment)
    this.sharedMats.stainless316 = new THREE.MeshStandardMaterial({
      color: 0xdce4ec,
      metalness: 0.92,
      roughness: 0.16
    });

    // 2. Anodized Aluminum (Frame profiles & brackets)
    this.sharedMats.aluminum = new THREE.MeshStandardMaterial({
      color: 0x90a4ae,
      metalness: 0.85,
      roughness: 0.32
    });

    // 3. Dark Industrial Enclosure Steel (Machine bodies & cabinets)
    this.sharedMats.machineDark = new THREE.MeshStandardMaterial({
      color: 0x1f2937,
      metalness: 0.65,
      roughness: 0.4
    });

    // 4. Yellow Safety Guard Powder-Coating
    this.sharedMats.safetyYellow = new THREE.MeshStandardMaterial({
      color: 0xf59e0b,
      metalness: 0.2,
      roughness: 0.35
    });

    // 5. Hazard Stripe Decal Material
    this.sharedMats.hazard = new THREE.MeshStandardMaterial({
      map: this.proceduralTextures.hazard,
      roughness: 0.5
    });

    // 6. Transparent Polycarbonate Safety Enclosure Glass
    this.sharedMats.safetyGlass = new THREE.MeshStandardMaterial({
      color: 0x93c5fd,
      transparent: true,
      opacity: 0.32,
      roughness: 0.08,
      metalness: 0.1
    });

    // 7. PET Transparent Beverage Bottle (Lightweight, single-pass render)
    this.sharedMats.petBottle = new THREE.MeshStandardMaterial({
      color: 0xdbeafe,
      transparent: true,
      opacity: 0.48,
      roughness: 0.12,
      metalness: 0.25
    });

    // 8. Aqua Pure Graphic Label
    this.sharedMats.bottleLabel = new THREE.MeshStandardMaterial({
      map: this.proceduralTextures.bottleLabel,
      roughness: 0.3,
      metalness: 0.1
    });

    // 9. Pure Drinking Water Liquid
    this.sharedMats.liquid = new THREE.MeshStandardMaterial({
      color: 0x00d2ff,
      roughness: 0.15,
      metalness: 0.1
    });

    // 10. Blue Bottle Cap
    this.sharedMats.bottleCap = new THREE.MeshStandardMaterial({
      color: 0x0284c7,
      roughness: 0.25,
      metalness: 0.2
    });

    // 11. Corrugated Cardboard Box
    this.sharedMats.carton = new THREE.MeshStandardMaterial({
      map: this.proceduralTextures.carton,
      roughness: 0.85,
      metalness: 0.05
    });

    // 12. Pressure Gauge Dial
    this.sharedMats.pressureGauge = new THREE.MeshStandardMaterial({
      map: this.proceduralTextures.pressureGauge,
      roughness: 0.3
    });

    // Shared Geometries
    this.sharedGeos.roller = new THREE.CylinderGeometry(0.045, 0.045, 1.15, 10);
    this.sharedGeos.roller.rotateX(Math.PI / 2);
  }

  // ==============================================================================
  // MULTI-SOURCE INDUSTRIAL LIGHTING
  // ==============================================================================

  setupLighting() {
    // 1. Ambient Fill Light
    const ambientLight = new THREE.AmbientLight(0xdbeafe, 0.7);
    this.scene.add(ambientLight);

    // 2. High-Bay Overhead Directional Sun Light (With Soft Shadows)
    const dirLight = new THREE.DirectionalLight(0xffffff, 1.25);
    dirLight.position.set(10, 24, 12);
    dirLight.castShadow = true;
    dirLight.shadow.mapSize.width = 1024;
    dirLight.shadow.mapSize.height = 1024;
    dirLight.shadow.camera.near = 0.5;
    dirLight.shadow.camera.far = 50;
    const d = 16;
    dirLight.shadow.camera.left = -d;
    dirLight.shadow.camera.right = d;
    dirLight.shadow.camera.top = d;
    dirLight.shadow.camera.bottom = -d;
    dirLight.shadow.bias = -0.0005;
    this.scene.add(dirLight);

    // 3. Station Focused Work Spotlights
    const spots = [
      { color: 0x38bdf8, x: -10, y: 8, z: 2.5, targetX: -10 },
      { color: 0x10b981, x: -4,  y: 8, z: 2.5, targetX: -4 },
      { color: 0x60a5fa, x: 0.5, y: 8, z: 2.5, targetX: 0.5 },
      { color: 0x38bdf8, x: 5.5, y: 8, z: 2.5, targetX: 5.5 },
      { color: 0xf59e0b, x: 10.5,y: 8, z: 2.5, targetX: 10.5 }
    ];

    spots.forEach(s => {
      const spot = new THREE.SpotLight(s.color, 1.4, 20, Math.PI / 5, 0.45);
      spot.position.set(s.x, s.y, s.z);
      spot.target.position.set(s.targetX, 1.2, 0);
      this.scene.add(spot);
      this.scene.add(spot.target);
    });

    // 4. Strobe Light for Vision QC Tunnel
    this.qcStrobeLight = new THREE.PointLight(0xffffff, 0, 4);
    this.qcStrobeLight.position.set(5.5, 2.1, 0);
    this.scene.add(this.qcStrobeLight);

    // 5. Emergency Alarm Flashing Strobe
    this.alarmLight = new THREE.PointLight(0xef4444, 0, 18);
    this.alarmLight.position.set(0, 6, 0);
    this.scene.add(this.alarmLight);
  }

  // ==============================================================================
  // FACTORY ARCHITECTURE & INFRASTRUCTURE
  // ==============================================================================

  buildFactoryArchitecture() {
    // 1. Polished Industrial Epoxy Floor
    const floorGeo = new THREE.PlaneGeometry(44, 24);
    const floorMat = new THREE.MeshStandardMaterial({
      map: this.proceduralTextures.floor,
      roughness: 0.28,
      metalness: 0.22
    });
    const floor = new THREE.Mesh(floorGeo, floorMat);
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    this.scene.add(floor);

    // 2. Concrete Structural Columns with Hazard Bases
    const colGeo = new THREE.BoxGeometry(0.65, 10, 0.65);
    const colMat = new THREE.MeshStandardMaterial({ color: 0x1f2937, roughness: 0.7 });
    const colCoords = [[-16, 5, -8], [16, 5, -8], [-16, 5, 8], [16, 5, 8]];

    colCoords.forEach(([x, y, z]) => {
      const col = new THREE.Mesh(colGeo, colMat);
      col.position.set(x, y, z);
      col.castShadow = true;
      this.scene.add(col);

      // Yellow Hazard Base
      const base = new THREE.Mesh(new THREE.BoxGeometry(0.8, 1.2, 0.8), this.sharedMats.hazard);
      base.position.set(x, 0.6, z);
      this.scene.add(base);
    });

    // 3. Overhead Steel Roof Trusses (Vì kèo thép không gian nhà xưởng)
    const trussMat = this.sharedMats.aluminum;
    for (let x = -14; x <= 14; x += 7) {
      const beam = new THREE.Mesh(new THREE.BoxGeometry(0.25, 0.35, 16), trussMat);
      beam.position.set(x, 8.5, 0);
      this.scene.add(beam);

      // Hanging Industrial UFO High-Bay LED Fixtures
      const fixture = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.45, 0.15, 16), this.sharedMats.machineDark);
      fixture.position.set(x, 7.8, 0);
      this.scene.add(fixture);

      const lampGlow = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.02, 16), new THREE.MeshBasicMaterial({ color: 0xffffff }));
      lampGlow.position.set(x, 7.72, 0);
      this.scene.add(lampGlow);
    }
  }

  // ==============================================================================
  // MODULAR CONVEYOR SYSTEM
  // ==============================================================================

  buildConveyorSystem() {
    const conveyorGroup = new THREE.Group();

    // 1. Conveyor Belt Bed
    const bed = new THREE.Mesh(
      new THREE.BoxGeometry(26, 0.16, 1.25),
      new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.85 })
    );
    bed.position.set(0, 1.2, 0);
    bed.receiveShadow = true;
    conveyorGroup.add(bed);

    // 2. Stainless Steel Guide Rails (Lan can dẫn hướng)
    const railL = new THREE.Mesh(new THREE.BoxGeometry(26, 0.18, 0.08), this.sharedMats.stainless316);
    railL.position.set(0, 1.36, 0.62);
    railL.castShadow = true;
    conveyorGroup.add(railL);

    const railR = new THREE.Mesh(new THREE.BoxGeometry(26, 0.18, 0.08), this.sharedMats.stainless316);
    railR.position.set(0, 1.36, -0.62);
    railR.castShadow = true;
    conveyorGroup.add(railR);

    // 3. Conveyor Base Hazard Stripe Skirt
    const skirtL = new THREE.Mesh(new THREE.BoxGeometry(26, 0.14, 0.02), this.sharedMats.hazard);
    skirtL.position.set(0, 1.15, 0.64);
    conveyorGroup.add(skirtL);

    const skirtR = new THREE.Mesh(new THREE.BoxGeometry(26, 0.14, 0.02), this.sharedMats.hazard);
    skirtR.position.set(0, 1.15, -0.64);
    conveyorGroup.add(skirtR);

    // 4. Heavy-duty Stainless Steel Support Legs
    const legGeo = new THREE.CylinderGeometry(0.06, 0.06, 1.2, 10);
    for (let x = -12; x <= 12; x += 3) {
      const leg1 = new THREE.Mesh(legGeo, this.sharedMats.stainless316);
      leg1.position.set(x, 0.6, 0.58);
      leg1.castShadow = true;
      conveyorGroup.add(leg1);

      const leg2 = new THREE.Mesh(legGeo, this.sharedMats.stainless316);
      leg2.position.set(x, 0.6, -0.58);
      leg2.castShadow = true;
      conveyorGroup.add(leg2);

      // Foot leveling pads
      const pad1 = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 0.04, 12), this.sharedMats.machineDark);
      pad1.position.set(x, 0.02, 0.58);
      conveyorGroup.add(pad1);

      const pad2 = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 0.04, 12), this.sharedMats.machineDark);
      pad2.position.set(x, 0.02, -0.58);
      conveyorGroup.add(pad2);
    }

    // 5. Drive Rollers (Con lăn quay thực tế)
    for (let x = -12.5; x <= 12.5; x += 0.8) {
      const roller = new THREE.Mesh(this.sharedGeos.roller, this.sharedMats.stainless316);
      roller.position.set(x, 1.2, 0);
      conveyorGroup.add(roller);
      this.rollers.push(roller);
    }

    // 6. SEW-Eurodrive Geared Motor Unit (Động cơ truyền động gắn sườn)
    const motor = new THREE.Mesh(new THREE.BoxGeometry(0.8, 0.6, 0.5), this.sharedMats.machineDark);
    motor.position.set(12.5, 0.85, 0.85);
    conveyorGroup.add(motor);

    const motorShaft = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.3, 12), this.sharedMats.stainless316);
    motorShaft.rotation.x = Math.PI / 2;
    motorShaft.position.set(12.5, 0.85, 0.55);
    conveyorGroup.add(motorShaft);

    this.scene.add(conveyorGroup);
  }

  // ==============================================================================
  // STATION 1: ROTARY INFEED UNSCRAMBLER (MÂM CẤP PHÔI CHAI XOAY)
  // ==============================================================================

  buildStation1Infeed() {
    const group = new THREE.Group();
    group.position.set(-10, 0, 0);

    // Rotary Turntable Base Table
    const base = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 1.7, 1.15, 24), this.sharedMats.machineDark);
    base.position.y = 0.575;
    base.castShadow = true;
    group.add(base);

    // Rotating Stainless Top Disc
    this.infeedDisc = new THREE.Mesh(new THREE.CylinderGeometry(1.5, 1.5, 0.08, 24), this.sharedMats.stainless316);
    this.infeedDisc.position.y = 1.2;
    group.add(this.infeedDisc);

    // Centrifugal Guide Deflector (Máng xoắn hướng tâm đưa chai vào line)
    const guideShape = new THREE.Mesh(new THREE.TorusGeometry(1.2, 0.04, 8, 24, Math.PI * 0.9), this.sharedMats.stainless316);
    guideShape.rotation.x = Math.PI / 2;
    guideShape.position.set(0, 1.35, 0);
    group.add(guideShape);

    // Bulk Preform Funnel Hopper (Phễu tiếp phôi trên cao)
    const hopper = new THREE.Mesh(new THREE.ConeGeometry(0.9, 1.2, 16, 1, true), this.sharedMats.stainless316);
    hopper.rotation.x = Math.PI;
    hopper.position.set(0, 2.6, -1.2);
    group.add(hopper);

    this.createStationHoloTag(group, "Trạm 1: Cấp Phôi Chai", 3.1, 0xea580c);
    this.scene.add(group);
    this.stations["infeed"] = group;
    this.interactiveObjects.push(base);
    base.userData = { station: "INFEED", name: "Trạm 1: Mâm Xoay Cấp Phôi Chai Tự Động", desc: "Đưa từng vỏ chai vào dây chuyền khi còn chỉ tiêu sản xuất và định mức vật tư dự trữ." };
  }

  // ==============================================================================
  // STATION 2: ROTARY LIQUID FILLING MONOBLOCK (CHIẾT RÓT CHẤT LỎNG 6 ĐẦU)
  // ==============================================================================

  buildStation2FillingMonoblock() {
    const group = new THREE.Group();
    group.position.set(-4, 0, 0);

    // Heavy Machine Foundation
    const pedestal = new THREE.Mesh(new THREE.BoxGeometry(2.4, 1.15, 2.2), this.sharedMats.machineDark);
    pedestal.position.y = 0.575;
    pedestal.castShadow = true;
    group.add(pedestal);

    // Rotary Carrousel Core (Trục xoay trung tâm)
    this.fillerCarrousel = new THREE.Group();
    this.fillerCarrousel.position.set(0, 1.2, 0);
    group.add(this.fillerCarrousel);

    const carrouselDisc = new THREE.Mesh(new THREE.CylinderGeometry(1.2, 1.2, 0.1, 24), this.sharedMats.stainless316);
    this.fillerCarrousel.add(carrouselDisc);

    // 6 Diving Filling Nozzles with Pneumatic Cylinders
    for (let i = 0; i < 6; i++) {
      const angle = (i / 6) * Math.PI * 2;
      const nx = Math.cos(angle) * 0.9;
      const nz = Math.sin(angle) * 0.9;

      const cylinderBody = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.35, 12), this.sharedMats.aluminum);
      cylinderBody.position.set(nx, 1.1, nz);
      this.fillerCarrousel.add(cylinderBody);

      const nozzlePiston = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.45, 12), this.sharedMats.stainless316);
      nozzlePiston.position.set(nx, 0.8, nz);
      this.fillerCarrousel.add(nozzlePiston);
      this.fillerPistons.push(nozzlePiston);

      // Liquid Jet Stream (Visible during active filling)
      const stream = new THREE.Mesh(new THREE.CylinderGeometry(0.015, 0.015, 0.4, 8), this.sharedMats.liquid);
      stream.position.set(nx, 0.55, nz);
      stream.visible = false;
      this.fillerCarrousel.add(stream);
      this.liquidStreams.push(stream);
    }

    // Top Stainless Steel 316L Liquid Reservoir Tank (Bồn đệm áp lực)
    this.liquidTankMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.85, 0.85, 1.3, 24), this.sharedMats.stainless316);
    this.liquidTankMesh.position.set(0, 2.7, 0);
    this.liquidTankMesh.castShadow = true;
    group.add(this.liquidTankMesh);

    // Glass Sight Tube (Ống thủy đo mực nước)
    const sightGlass = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 1.1, 12), this.sharedMats.safetyGlass);
    sightGlass.position.set(0.87, 2.7, 0);
    group.add(sightGlass);

    this.sightGlassLevel = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.9, 12), this.sharedMats.liquid);
    this.sightGlassLevel.position.set(0.87, 2.6, 0);
    group.add(this.sightGlassLevel);

    // Sanitary Tri-Clamp Supply Pipes & Flanged Bypass
    const pipe = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 1.8, 12), this.sharedMats.stainless316);
    pipe.position.set(0, 3.8, 0);
    group.add(pipe);

    // Analog Pressure Gauge mounted on sanitary pipe
    const gauge = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.06, 16), this.sharedMats.pressureGauge);
    gauge.rotation.x = Math.PI / 2;
    gauge.position.set(0, 3.6, 0.4);
    group.add(gauge);

    this.createStationHoloTag(group, "Trạm 2: Chiết Rót", 4.3, 0xea580c);
    this.scene.add(group);
    this.stations["filling"] = group;
    this.interactiveObjects.push(pedestal);
    pedestal.userData = { station: "FILLING", name: "Trạm 2: Cụm Chiết Rót Định Lượng", desc: "Chiết rót dung dịch theo đúng thể tích và tốc độ công thức của mặt hàng đang sản xuất." };
  }

  // ==============================================================================
  // STATION 3: ROTARY CAPPING TOWER (THÁP ĐÓNG NẮP CHAI TỰ ĐỘNG)
  // ==============================================================================

  buildStation3CappingTower() {
    const group = new THREE.Group();
    group.position.set(0.5, 0, 0);

    const base = new THREE.Mesh(new THREE.BoxGeometry(2.0, 1.15, 2.0), this.sharedMats.machineDark);
    base.position.y = 0.575;
    base.castShadow = true;
    group.add(base);

    // Capping Rotary Carrousel
    this.capperCarrousel = new THREE.Group();
    this.capperCarrousel.position.set(0, 1.2, 0);
    group.add(this.capperCarrousel);

    const disc = new THREE.Mesh(new THREE.CylinderGeometry(0.9, 0.9, 0.08, 20), this.sharedMats.stainless316);
    this.capperCarrousel.add(disc);

    // 4 Magnetic Torque Capping Chucks (Đầu vặn nắp từ tính)
    for (let i = 0; i < 4; i++) {
      const angle = (i / 4) * Math.PI * 2;
      const cx = Math.cos(angle) * 0.65;
      const cz = Math.sin(angle) * 0.65;

      const chuck = new THREE.Mesh(new THREE.CylinderGeometry(0.065, 0.065, 0.35, 16), this.sharedMats.stainless316);
      chuck.position.set(cx, 0.9, cz);
      this.capperCarrousel.add(chuck);
      this.capperSpindles.push(chuck);
    }

    // Vibratory Cap Sorter Bowl on Top (Phễu rung xoắn ốc cấp nắp)
    const sorterBowl = new THREE.Mesh(new THREE.CylinderGeometry(0.95, 0.65, 0.55, 20), this.sharedMats.stainless316);
    sorterBowl.position.set(0, 2.8, -0.4);
    group.add(sorterBowl);

    // Helical Chute feeding caps down to conveyor (Máng dẫn nắp)
    const chute = new THREE.Mesh(new THREE.BoxGeometry(0.08, 1.2, 0.12), this.sharedMats.aluminum);
    chute.rotation.z = 0.35;
    chute.position.set(0.3, 2.1, 0.2);
    group.add(chute);

    this.createStationHoloTag(group, "Trạm 3: Đóng Nắp Chai", 3.4, 0xea580c);
    this.scene.add(group);
    this.stations["capping"] = group;
    this.interactiveObjects.push(base);
    base.userData = { station: "CAPPING", name: "Trạm 3: Tháp Siết Nắp Tự Động", desc: "Thực hiện đóng và siết nắp chai với bộ đệm hữu hạn giữa các trạm nối tiếp." };
  }

  // ==============================================================================
  // STATION 4: HIGH-SPEED VISION QC INSPECTION TUNNEL (KIỂM ĐỊNH THỊ GIÁC MÁY)
  // ==============================================================================

  buildStation4VisionQC() {
    const group = new THREE.Group();
    group.position.set(5.5, 0, 0);

    // Matte Black Darkroom Inspection Tunnel (Hầm chụp ảnh quang học cách sáng)
    const tunnel = new THREE.Mesh(new THREE.BoxGeometry(1.4, 1.3, 1.35), new THREE.MeshStandardMaterial({
      color: 0x111827,
      roughness: 0.9,
      metalness: 0.2
    }));
    tunnel.position.set(0, 1.85, 0);
    tunnel.castShadow = true;
    group.add(tunnel);

    // Dual Industrial Machine Vision Cameras (Cognex / Keyence style)
    const camBody = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.2, 0.35), this.sharedMats.machineDark);
    camBody.position.set(0, 2.2, 0.72);
    group.add(camBody);

    const lens = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.12, 16), this.sharedMats.stainless316);
    lens.rotation.x = Math.PI / 2;
    lens.position.set(0, 2.2, 0.52);
    group.add(lens);

    // Collimated Red Laser Trigger Beam crossing the conveyor
    const laserMat = new THREE.LineBasicMaterial({ color: 0xff0044, linewidth: 2 });
    const laserGeo = new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(-0.4, 1.7, 0.55),
      new THREE.Vector3(-0.4, 1.7, -0.55)
    ]);
    this.qcLaser = new THREE.Line(laserGeo, laserMat);
    group.add(this.qcLaser);

    // Pneumatic Defect Rejection Pusher & Reject Chute (Xi-lanh đẩy chai lỗi)
    this.rejectPusher = new THREE.Group();
    this.rejectPusher.position.set(0.6, 1.65, -0.65);

    const cylinderBody = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.18, 0.4), this.sharedMats.machineDark);
    this.rejectPusher.add(cylinderBody);

    this.rejectPusherPiston = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.35, 12), this.sharedMats.stainless316);
    this.rejectPusherPiston.rotation.x = Math.PI / 2;
    this.rejectPusherPiston.position.z = 0.2;
    this.rejectPusher.add(this.rejectPusherPiston);
    group.add(this.rejectPusher);

    // Reject Bottle Tray (Bàn trượt hứng phế phẩm)
    const tray = new THREE.Mesh(new THREE.BoxGeometry(0.8, 0.05, 0.9), this.sharedMats.aluminum);
    tray.position.set(0.6, 1.18, 0.85);
    group.add(tray);

    this.createStationHoloTag(group, "Trạm 4: Kiểm Tra CL", 2.8, 0xea580c);
    this.scene.add(group);
    this.stations["qc"] = group;
    this.interactiveObjects.push(tunnel);
    tunnel.userData = { station: "QC", name: "Trạm 4: Buồng Kiểm Tra Chất Lượng Tự Động", desc: "Đo kiểm thể tích chiết rót, lực siết nắp và tự động loại bỏ chai không đạt chuẩn ra khay phế phẩm." };
  }

  // ==============================================================================
  // STATION 5: CARTESIAN GANTRY CASE PACKER (ROBOT ĐÓNG THÙNG CARTON)
  // ==============================================================================

  buildStation5CasePacker() {
    const group = new THREE.Group();
    group.position.set(10.5, 0, 0);

    // T-Slot Aluminum Extrusion Gantry Frame (Khung nhôm định hình 80x80)
    const frameMat = this.sharedMats.aluminum;
    const posts = [[-0.8, 1.6, -1.1], [0.8, 1.6, -1.1], [-0.8, 1.6, 1.1], [0.8, 1.6, 1.1]];
    posts.forEach(([x, y, z]) => {
      const p = new THREE.Mesh(new THREE.BoxGeometry(0.1, 3.2, 0.1), frameMat);
      p.position.set(x, y, z);
      p.castShadow = true;
      group.add(p);
    });

    // Top Cross Beams
    const beamX1 = new THREE.Mesh(new THREE.BoxGeometry(1.7, 0.1, 0.1), frameMat);
    beamX1.position.set(0, 3.2, -1.1);
    group.add(beamX1);

    const beamX2 = new THREE.Mesh(new THREE.BoxGeometry(1.7, 0.1, 0.1), frameMat);
    beamX2.position.set(0, 3.2, 1.1);
    group.add(beamX2);

    // Robotic Pick-and-Place Head (Đầu gắp chân không di chuyển)
    this.robotGantry = new THREE.Group();
    this.robotGantry.position.set(0, 2.9, 0);

    const carriage = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.12, 1.8), this.sharedMats.machineDark);
    this.robotGantry.add(carriage);

    this.robotGantryHead = new THREE.Mesh(new THREE.BoxGeometry(0.35, 0.45, 0.35), this.sharedMats.stainless316);
    this.robotGantryHead.position.set(0, -0.3, 0);
    this.robotGantry.add(this.robotGantryHead);

    // 4 Vacuum Suction Cups (Núm hút chân không gắp chai)
    for (let i = 0; i < 4; i++) {
      const sx = (i % 2 === 0 ? -0.1 : 0.1);
      const sz = (i < 2 ? -0.1 : 0.1);
      const cup = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.02, 0.1, 12), this.sharedMats.machineDark);
      cup.position.set(sx, -0.55, sz);
      this.robotGantryHead.add(cup);
    }
    group.add(this.robotGantry);

    // Corrugated Cardboard Shipping Boxes on Side Roller Conveyor
    const box1 = new THREE.Mesh(new THREE.BoxGeometry(0.85, 0.65, 0.85), this.sharedMats.carton);
    box1.position.set(0, 0.8, -1.5);
    box1.castShadow = true;
    group.add(box1);

    // Wooden Pallet on the floor
    const pallet = new THREE.Mesh(new THREE.BoxGeometry(1.4, 0.15, 1.4), new THREE.MeshStandardMaterial({ color: 0x926639, roughness: 0.9 }));
    pallet.position.set(0, 0.08, -1.5);
    group.add(pallet);

    this.createStationHoloTag(group, "Trạm 5: Đóng Thùng", 3.6, 0xea580c);
    this.scene.add(group);
    this.stations["packing"] = group;
    this.interactiveObjects.push(box1);
    box1.userData = { station: "PACKING", name: "Trạm 5: Đóng Thùng & Xếp Kiện Thành Phẩm", desc: "Tiếp nhận chai đạt chất lượng ở cuối dây chuyền, ghi nhận sản lượng hoàn thành vào lô thành phẩm." };
  }

  // ==============================================================================
  // FACTORY PERIMETER SAFETY ENCLOSURE & EMERGENCY STOP (HÀNG RÀO AN TOÀN OSHA)
  // ==============================================================================

  buildSafetyEnclosure() {
    const enclosureGroup = new THREE.Group();
    const postGeo = new THREE.BoxGeometry(0.08, 2.2, 0.08);

    // Yellow Safety Posts along perimeter
    const xPositions = [-14, -8, -2, 4, 10, 14];
    xPositions.forEach(x => {
      // Front posts
      const postF = new THREE.Mesh(postGeo, this.sharedMats.safetyYellow);
      postF.position.set(x, 1.1, 2.2);
      postF.castShadow = true;
      enclosureGroup.add(postF);

      // Back posts
      const postB = new THREE.Mesh(postGeo, this.sharedMats.safetyYellow);
      postB.position.set(x, 1.1, -2.2);
      postB.castShadow = true;
      enclosureGroup.add(postB);
    });

    // Clear Polycarbonate Protective Screens between posts
    for (let i = 0; i < xPositions.length - 1; i++) {
      const xMid = (xPositions[i] + xPositions[i + 1]) / 2;
      const span = xPositions[i + 1] - xPositions[i] - 0.1;

      // Front screen
      const screenF = new THREE.Mesh(new THREE.BoxGeometry(span, 1.8, 0.02), this.sharedMats.safetyGlass);
      screenF.position.set(xMid, 1.1, 2.2);
      enclosureGroup.add(screenF);

      // Back screen
      const screenB = new THREE.Mesh(new THREE.BoxGeometry(span, 1.8, 0.02), this.sharedMats.safetyGlass);
      screenB.position.set(xMid, 1.1, -2.2);
      enclosureGroup.add(screenB);
    }

    // Emergency Stop Mushroom Buttons on End Posts
    [-14, 14].forEach(x => {
      const eBox = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.16, 0.12), this.sharedMats.safetyYellow);
      eBox.position.set(x, 1.3, 2.26);
      enclosureGroup.add(eBox);

      const eBtn = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.04, 16), new THREE.MeshBasicMaterial({ color: 0xef4444 }));
      eBtn.rotation.x = Math.PI / 2;
      eBtn.position.set(x, 1.3, 2.34);
      enclosureGroup.add(eBtn);
    });

    this.scene.add(enclosureGroup);
  }

  // ==============================================================================
  // CENTRAL SCADA ELECTRICAL CABINET (TỦ ĐIỆN RITTAL VỚI MÀN HÌNH HMI LIVE)
  // ==============================================================================

  buildElectricalCabinet() {
    const cabGroup = new THREE.Group();
    cabGroup.position.set(-13, 0, -4);

    // Rittal Steel Enclosure
    const cabinet = new THREE.Mesh(
      new THREE.BoxGeometry(1.6, 2.5, 0.8),
      new THREE.MeshStandardMaterial({ color: 0x374151, metalness: 0.7, roughness: 0.3 })
    );
    cabinet.position.y = 1.25;
    cabinet.castShadow = true;
    cabGroup.add(cabinet);

    // Live Dynamic SCADA HMI Screen (Cập nhật thời gian thực)
    const screenGeo = new THREE.PlaneGeometry(1.2, 0.85);
    const screenMat = new THREE.MeshBasicMaterial({ map: this.proceduralTextures.hmi });
    const screen = new THREE.Mesh(screenGeo, screenMat);
    screen.position.set(0, 1.5, 0.405);
    cabGroup.add(screen);

    // Rotary Main Power Disconnect Handle
    const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.05, 12), new THREE.MeshBasicMaterial({ color: 0xef4444 }));
    handle.rotation.x = Math.PI / 2;
    handle.position.set(0.5, 0.7, 0.41);
    cabGroup.add(handle);

    this.scene.add(cabGroup);
  }

  // ==============================================================================
  // 3-COLOR ANDON TOWER LIGHT
  // ==============================================================================

  buildAndonTower() {
    const andonGroup = new THREE.Group();
    andonGroup.position.set(-13, 2.5, -4);

    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 1.0, 10), this.sharedMats.aluminum);
    pole.position.y = 0.5;
    andonGroup.add(pole);

    this.andonLights.green = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.14, 12), new THREE.MeshBasicMaterial({ color: 0x10b981 }));
    this.andonLights.green.position.y = 1.08;
    andonGroup.add(this.andonLights.green);

    this.andonLights.amber = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.14, 12), new THREE.MeshBasicMaterial({ color: 0x451a03 }));
    this.andonLights.amber.position.y = 1.24;
    andonGroup.add(this.andonLights.amber);

    this.andonLights.red = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.14, 12), new THREE.MeshBasicMaterial({ color: 0x450a0a }));
    this.andonLights.red.position.y = 1.40;
    andonGroup.add(this.andonLights.red);

    this.scene.add(andonGroup);
  }

  // ==============================================================================
  // REALISTIC CONTOURED BEVERAGE BOTTLE POOL
  // ==============================================================================

  initBottlePool() {
    const spacing = 1.5;
    for (let i = 0; i < 37; i++) {
      const bottle = this.createContouredBottleMesh();
      bottle.position.set(-12 + i * spacing, 1.32, 0);
      bottle.userData = {
        baseX: -12 + i * spacing,
        filled: false,
        capped: false,
        rejected: false,
        liquidMesh: bottle.getObjectByName("liquid"),
        capMesh: bottle.getObjectByName("cap")
      };
      bottle.visible = false;
      this.scene.add(bottle);
      this.bottles.push(bottle);
    }
  }

  createContouredBottleMesh() {
    const bottleGroup = new THREE.Group();

    // 1. Transparent PET Ribbed Outer Body
    const bodyGeo = new THREE.CylinderGeometry(0.18, 0.18, 0.58, 14);
    const body = new THREE.Mesh(bodyGeo, this.sharedMats.petBottle);
    body.position.y = 0.29;
    bottleGroup.add(body);

    // 2. Graphic Brand Label wrapped around center
    const labelGeo = new THREE.CylinderGeometry(0.182, 0.182, 0.26, 16);
    const label = new THREE.Mesh(labelGeo, this.sharedMats.bottleLabel);
    label.position.y = 0.28;
    bottleGroup.add(label);

    // 3. Tapered Shoulder & Neck
    const neckGeo = new THREE.CylinderGeometry(0.08, 0.18, 0.24, 14);
    const neck = new THREE.Mesh(neckGeo, this.sharedMats.petBottle);
    neck.position.y = 0.69;
    bottleGroup.add(neck);

    // 4. Liquid Content Inside (Rises dynamically during filling)
    const liquidGeo = new THREE.CylinderGeometry(0.165, 0.165, 0.54, 12);
    liquidGeo.translate(0, 0.27, 0); // Pivot at bottom
    const liquid = new THREE.Mesh(liquidGeo, this.sharedMats.liquid);
    liquid.name = "liquid";
    liquid.scale.y = 0.001; // Empty initially
    bottleGroup.add(liquid);

    // 5. Bottle Cap
    const capGeo = new THREE.CylinderGeometry(0.09, 0.09, 0.07, 14);
    const cap = new THREE.Mesh(capGeo, this.sharedMats.bottleCap);
    cap.name = "cap";
    cap.position.y = 0.83;
    cap.visible = false;
    bottleGroup.add(cap);

    return bottleGroup;
  }

  createStationHoloTag(parent, text, heightY, colorHex) {
    const canvas = document.createElement('canvas');
    canvas.width = 280;
    canvas.height = 64;
    const ctx = canvas.getContext('2d');

    ctx.fillStyle = "#111111";
    ctx.fillRect(0, 0, 280, 64);

    ctx.fillStyle = `#${colorHex.toString(16).padStart(6, '0')}`;
    ctx.fillRect(0, 0, 8, 64);
    ctx.lineWidth = 2;
    ctx.strokeStyle = "#ffffff";
    ctx.strokeRect(1, 1, 278, 62);

    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 20px 'Plus Jakarta Sans', sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 144, 32);

    const texture = new THREE.CanvasTexture(canvas);
    const spriteMat = new THREE.SpriteMaterial({ map: texture, transparent: true });
    const sprite = new THREE.Sprite(spriteMat);
    sprite.position.set(0, heightY, 0);
    sprite.scale.set(2.5, 0.58, 1);
    parent.add(sprite);
  }

  // ==============================================================================
  // MAIN ANIMATION LOOP (LOCKED 60 FPS WITHOUT DELTA STUTTER)
  // ==============================================================================

  animate() {
    this.animationFrameId = requestAnimationFrame(() => this.animate());

    const delta = Math.min(this.clock.getDelta(), 0.05);
    const now = performance.now();

    // 1. Controls Update
    if (this.controls) this.controls.update();

    // 2. Refresh Live HMI Screen (Throttled to 5 FPS to preserve 60 FPS rendering)
    if (now - this.lastHmiRender > 200) {
      this.renderHmiScreen();
      this.lastHmiRender = now;
    }

    // 3. Drive Active Line Machinery
    if (this.isRunning && this.lineSpeed > 0) {
      const speedNorm = this.lineSpeed / 60.0; // Normalized speed factor
      const moveDistance = speedNorm * delta * 2.8;

      // Rotate Conveyor Rollers
      this.rollers.forEach(r => r.rotateY(moveDistance * 4.5));

      // Rotate Infeed Turntable
      if (this.stationActive('INFEED') && this.infeedDisc) this.infeedDisc.rotateY(moveDistance * 1.8);

      // Rotate Monoblock Filling Carrousel & Reciprocate Diving Nozzles
      if (this.stationActive('FILLING') && this.fillerCarrousel) {
        this.fillerCarrousel.rotateY(moveDistance * 2.2);
        const cycle = Math.sin(now * 0.005 * speedNorm);
        this.fillerPistons.forEach((p, idx) => {
          p.position.y = 0.8 + Math.sin(now * 0.005 * speedNorm + idx) * 0.12;
        });
        this.liquidStreams.forEach(s => s.visible = cycle > 0.2);
      }

      // Rotate Capping Carrousel & Vertical Torque Motion
      if (this.stationActive('CAPPING') && this.capperCarrousel) {
        this.capperCarrousel.rotateY(moveDistance * 2.2);
        this.capperSpindles.forEach((s, idx) => {
          s.position.y = 0.9 + Math.sin(now * 0.006 * speedNorm + idx) * 0.08;
        });
      }

      // Vision QC Strobe Light Pulse
      if (this.stationActive('QC') && this.qcStrobeLight) {
        this.qcStrobeLight.intensity = Math.sin(now * 0.02 * speedNorm) > 0.7 ? 2.5 : 0;
      }

      // Cartesian Case Packer Gantry Motion
      if (this.stationActive('PACKING') && this.robotGantry && this.robotGantryHead) {
        this.robotGantryHead.position.z = Math.sin(now * 0.002 * speedNorm) * 0.7;
        this.robotGantryHead.position.y = -0.3 + Math.abs(Math.sin(now * 0.004 * speedNorm)) * 0.25;
      }

      // WIP positions are assigned only by updateState, never by animation time.

    }

    // 4. Emergency Alarm Beacon Rotation (If Fault State)
    if (this.alarmLight) {
      if (this.hasFault) {
        this.alarmLight.intensity = Math.sin(now * 0.01) > 0 ? 3.0 : 0.2;
      } else {
        this.alarmLight.intensity = 0;
      }
    }

    // 5. Render Scene
    this.renderer.render(this.scene, this.camera);
  }

  recycleBottle(bottle) {
    bottle.position.set(-12, 1.32, 0);
    bottle.userData.filled = false;
    bottle.userData.capped = false;
    bottle.userData.liquidMesh.scale.y = 0.001;
    bottle.userData.capMesh.visible = false;
    // This view illustrates motion; actual reject counts come only from the process.
    bottle.userData.rejected = false;
  }

  // ==============================================================================
  // REAL-TIME STATE SHADOWING (OPC UA / MQTT)
  // ==============================================================================

  stationActive(name) {
    return this.isRunning && this.stationSnapshot?.some(s=>s.station===name && s.status==='PROCESSING' && !s.fault);
  }

  updateState(telemetry) {
    this.stationSnapshot = telemetry.stations || [];
    this.sourceQuality = telemetry.data_quality;
    this.refreshFaceplate();
    this.hasFault = telemetry.data_quality==='GOOD' && (telemetry.state==='FAULT' || this.stationSnapshot.some(s=>s.fault));
    const tokens = window.projectTwinWip(telemetry);
    this.bottles.forEach((b,i)=>{
      const token=tokens[i];
      b.visible=!!token;
      if(token) {
        b.position.set(token.x,1.32,0);
        b.userData.liquidMesh.scale.y=Math.max(0.001,token.fill);
        b.userData.capMesh.visible=token.cap;
      }
    });
    this.liquidStreams?.forEach(s=>s.visible=false);
    if(this.qcStrobeLight) this.qcStrobeLight.intensity=0;
    this.currentMachineState = telemetry.state || "IDLE";
    this.lineSpeed = telemetry.motor_speed || 0;
    this.tankLevel = telemetry.tank_level ?? 85.0;
    this.orderId = telemetry.order_id || "—";
    this.goodCount = telemetry.good_count || 0;
    this.scrapCount = telemetry.scrap_count || 0;
    this.isRunning = telemetry.data_quality === "GOOD" && this.currentMachineState === "RUNNING";

    // Sight Glass fluid level
    if (this.sightGlassLevel) {
      this.sightGlassLevel.scale.y = Math.max(0.05, this.tankLevel / 100.0);
    }

    // Andon Tower Lights
    if (this.andonLights.green && this.andonLights.amber && this.andonLights.red) {
      if (this.isRunning && !this.hasFault) {
        this.andonLights.green.material.color.setHex(0x10b981);
        this.andonLights.amber.material.color.setHex(0x451a03);
        this.andonLights.red.material.color.setHex(0x450a0a);
      } else if (this.hasFault) {
        this.andonLights.green.material.color.setHex(0x064e3b);
        this.andonLights.amber.material.color.setHex(0x451a03);
        this.andonLights.red.material.color.setHex(0xef4444);
      } else {
        // IDLE / SUSPENDED
        this.andonLights.green.material.color.setHex(0x064e3b);
        this.andonLights.amber.material.color.setHex(0xf59e0b);
        this.andonLights.red.material.color.setHex(0x450a0a);
      }
    }
  }

  // ==============================================================================
  // CUSTOM 3D CAD (.GLB / .GLTF) LOADER
  // ==============================================================================

  loadCustomGLB(fileOrUrl) {
    if (typeof THREE.GLTFLoader === 'undefined') {
      alert("Trình tải GLTFLoader chưa được nạp. Vui lòng kiểm tra lại file GLTFLoader.js");
      return;
    }

    const loader = new THREE.GLTFLoader();
    const handleLoadedGltf = (gltf) => {
      if (this.customModelGroup) {
        this.scene.remove(this.customModelGroup);
      }

      this.customModelGroup = gltf.scene;
      const box = new THREE.Box3().setFromObject(this.customModelGroup);
      const size = box.getSize(new THREE.Vector3());
      const maxDim = Math.max(size.x, size.y, size.z);
      const targetScale = 20 / maxDim;
      this.customModelGroup.scale.set(targetScale, targetScale, targetScale);
      this.customModelGroup.position.set(0, 1.2, 0);

      this.scene.add(this.customModelGroup);
      alert("Đã nạp thành công mô hình 3D CAD (.glb) vào nhà máy số!");
      this.setCameraView('overview');
    };

    if (typeof fileOrUrl === 'string') {
      loader.load(fileOrUrl, handleLoadedGltf, undefined, err => alert("Lỗi nạp file GLB: " + err));
    } else {
      const reader = new FileReader();
      reader.onload = (e) => {
        const contents = e.target.result;
        loader.parse(contents, '', handleLoadedGltf, err => alert("Lỗi phân tích cú pháp GLB: " + err));
      };
      reader.readAsArrayBuffer(fileOrUrl);
    }
  }

  // ==============================================================================
  // CAMERA PRESETS & SMOOTH TWEEN
  // ==============================================================================

  setCameraView(viewName) {
    if (!this.controls) return;
    switch (viewName) {
      case 'overview':
        this.tweenCamera({ x: 0, y: 10.5, z: 19.5 }, { x: 0, y: 1.8, z: 0 });
        break;
      case 'infeed':
        this.tweenCamera({ x: -10, y: 3.8, z: 5.5 }, { x: -10, y: 1.4, z: 0 });
        break;
      case 'filling':
        this.tweenCamera({ x: -4, y: 4.2, z: 5.5 }, { x: -4, y: 2.1, z: 0 });
        break;
      case 'capping':
        this.tweenCamera({ x: 0.5, y: 3.8, z: 5.0 }, { x: 0.5, y: 1.9, z: 0 });
        break;
      case 'qc':
        this.tweenCamera({ x: 5.5, y: 3.5, z: 5.0 }, { x: 5.5, y: 1.7, z: 0 });
        break;
      case 'packing':
        this.tweenCamera({ x: 10.5, y: 4.2, z: 6.0 }, { x: 10.5, y: 1.7, z: 0 });
        break;
      case 'operator':
        this.tweenCamera({ x: -2, y: 2.8, z: 7.5 }, { x: 0, y: 1.8, z: 0 });
        break;
    }
  }

  tweenCamera(targetPos, targetLookAt) {
    const startPos = { ...this.camera.position };
    const startTarget = { ...this.controls.target };
    const startTime = performance.now();

    const animateTween = (now) => {
      const elapsed = (now - startTime) / 600;
      const t = Math.min(1.0, elapsed);
      const ease = t < 0.5 ? 4 * t * t * t : (t - 1) * (2 * t - 2) * (2 * t - 2) + 1;

      this.camera.position.x = startPos.x + (targetPos.x - startPos.x) * ease;
      this.camera.position.y = startPos.y + (targetPos.y - startPos.y) * ease;
      this.camera.position.z = startPos.z + (targetPos.z - startPos.z) * ease;

      this.controls.target.x = startTarget.x + (targetLookAt.x - startTarget.x) * ease;
      this.controls.target.y = startTarget.y + (targetLookAt.y - startTarget.y) * ease;
      this.controls.target.z = startTarget.z + (targetLookAt.z - startTarget.z) * ease;

      if (t < 1.0) {
        requestAnimationFrame(animateTween);
      }
    };
    requestAnimationFrame(animateTween);
  }

  // ==============================================================================
  // CLICK TO INSPECT MACHINERY
  // ==============================================================================

  onCanvasClick(event) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.mouse.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this.mouse.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;

    this.raycaster.setFromCamera(this.mouse, this.camera);
    const intersects = this.raycaster.intersectObjects(this.interactiveObjects, true);

    if (intersects.length > 0) {
      const obj = intersects[0].object;
      const data = obj.userData;
      if (data && data.name) {
        this.showStationInfoModal(data.name, data.desc, data.station);
      }
    }
  }

  showStationInfoModal(title, desc, station) {
    this.inspectedStation = station;
    const existing = document.getElementById("station-3d-modal");
    if (existing) existing.remove();

    const modal = document.createElement("div");
    modal.id = "station-3d-modal";
    modal.className = "station-3d-modal";
    modal.innerHTML = `
      <div class="s-modal-content">
        <div class="s-modal-header">
          <h4>${title}</h4>
          <span class="close-x" onclick="document.getElementById('station-3d-modal').remove()">×</span>
        </div>
        <p class="s-modal-desc">${desc}</p>
        <div class="s-modal-specs">
          <div id="station-faceplate-live"></div>
          <div>Tốc độ chuyền: <strong>${Math.round(this.lineSpeed)} chai/phút</strong></div>
          <div>Mực bồn dịch: <strong>${Math.round(this.tankLevel)}%</strong></div>
        </div>
      </div>
    `;
    this.container.appendChild(modal);
    this.refreshFaceplate();
  }

  refreshFaceplate() {
    const el=document.getElementById('station-faceplate-live');
    if(!el) return;
    const vi=v=>window.viLabel?window.viLabel(v):v;
    const s=this.stationSnapshot?.find(s=>s.station===this.inspectedStation);
    el.textContent=this.sourceQuality!=='GOOD'?'Nguồn dữ liệu chưa đồng bộ':s?`${vi(s.station)}: ${vi(s.status)} · Đang giữ chai: ${s.busy?'Có':'Không'} · Chu kỳ: ${Math.round(s.progress*100)}% · Đã qua trạm: ${s.completed} · Lỗi: ${Math.round(s.fault_sec)}s / Bị chặn: ${Math.round(s.blocked_sec)}s / Chờ phôi: ${Math.round(s.starved_sec)}s`:'Chưa có lần chạy đang hoạt động để đọc chi tiết trạm';
  }

  onWindowResize() {
    if (!this.container || !this.renderer || !this.camera) return;
    const width = this.container.clientWidth;
    if (!width) return;
    const height = this.container.clientHeight || 480;
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height);
  }

  toggleFullscreen() {
    if (!document.fullscreenElement) {
      this.container.requestFullscreen().catch(err => {
        alert(`Không thể mở chế độ toàn màn hình: ${err.message}`);
      });
    } else {
      document.exitFullscreen();
    }
  }
}

window.Factory3DDigitalTwin = Factory3DDigitalTwin;
