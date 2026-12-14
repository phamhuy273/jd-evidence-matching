// Dimensions are in model units. Pivot points sit at the neck, shoulders and jaw.
export function buildStylizedEvi(T) {
  const root = new T.Group();
  root.name = "Evi";
  const satin = (color, roughness = .46) => new T.MeshStandardMaterial({color, roughness});
  const white = satin(0xf7f8ff), pearl = satin(0xdce3f1), seam = satin(0x8998b1);
  const blue = satin(0x235ac2,.32), azure = satin(0x4388f4,.32), dark = satin(0x12213c);
  const violetMat = satin(0x9761ef);
  violetMat.emissive.set(0x6324c6);
  const cyanIrisMat = satin(0x54c4ed);
  cyanIrisMat.emissive.set(0x2577b9);
  const glass = satin(0x071427,.24), shine = new T.MeshBasicMaterial({color:0xffffff});
  const sphere = new T.SphereGeometry(1,32,20);
  function add(parent, object, x=0,y=0,z=0) {
    parent.add(object);
    object.position.set(x,y,z);
    return object;
  }
  const group = (parent,...pos) => add(parent,new T.Group(),...pos);
  function oval(parent,mat,x,y,z,w,h,d,angle=0) {
    const mesh=add(parent,new T.Mesh(sphere,mat),x,y,z);
    mesh.scale.set(w,h,d);
    mesh.rotation.z=angle;
    return mesh;
  }
  function stroke(parent,mat,r,points) {
    const curve = new T.CatmullRomCurve3(points.map(p=>new T.Vector3(...p)));
    return add(parent,new T.Mesh(new T.TubeGeometry(curve,24,r,8),mat));
  }
  // Rounded shell with flatter cheeks and underside than an ellipsoid.
  const headGroup=group(root,0,.435);
  const shell=new T.SphereGeometry(1,64,40);
  const pos=shell.attributes.position;
  const rounded=v=>Math.sign(v)*Math.abs(v)**.79;
  for(let i=0;i<pos.count;i++){
    pos.setXYZ(i,.635*rounded(pos.getX(i)),.535*rounded(pos.getY(i)),.545*rounded(pos.getZ(i)));
  }
  function smoothPoles(geometry,segments){
    geometry.computeVertexNormals();
    const n=geometry.attributes.normal;
    for(let i=0;i<=segments;i++){
      n.setXYZ(i,0,1,0);
      n.setXYZ(n.count-1-i,0,-1,0);
    }
  }
  smoothPoles(shell,64);
  add(headGroup,new T.Mesh(shell,white));
  const earCups=[],earTufts=[];
  for(const s of [-1,1]){
    const cup=group(headGroup,.622*s,-.04);
    earCups.push(cup);
    oval(cup,blue,0,0,0,.066,.196,.196);
    oval(cup,white,.047*s,0,0,.027,.142,.142);
    stroke(headGroup,seam,.004,[[.39*s,.46,0],[.52*s,.344,0],[.59*s,.235,0],[.62*s,.124,0]]);
  }
  function seamLine(side, points){
    const n=2/.79;
    stroke(headGroup,seam,.004,points.map(([x,y])=>{
      const r=1-Math.abs(x/.635)**n-Math.abs(y/.535)**n;
      return [x,y,side*(.545*Math.pow(r,1/n)+.001)];
    }));
  }
  for(const side of [-1,1]){
    seamLine(side,[[-.204,.489],[-.157,.39],[-.09,.379],[-.05,.334],
      [.05,.334],[.09,.379],[.157,.39],[.204,.489]]);
    if(side===-1) seamLine(-1,[[-.49,-.28],[-.37,-.22],[-.30,-.126],[-.22,-.11],[0,-.11],
      [.22,-.11],[.30,-.126],[.37,-.22],[.49,-.28]]);
    seamLine(1,[[side*.432,-.29],[side*.47,-.34],[side*.473,-.368]]);
  }
  const antennaGroup=group(headGroup,.269,.492,-.046);
  oval(antennaGroup,blue,0,0,0,.055,.045,.055);
  stroke(antennaGroup,blue,.017,[[0,0,0],[.03,.115,0],[.005,.244,0]]);
  stroke(antennaGroup,blue,.015,[[.027,.085,0],[.07,.13,0],[.15,.159,0]]);
  oval(antennaGroup,azure,.005,.244,0,.046,.046,.046);
  oval(antennaGroup,violetMat,.15,.159,0,.045,.045,.045);

  // Swept two-tone brow. Each section specifies centre and vertical/depth radii.
  function plume(parent,mat,sections){
    const geometry=new T.SphereGeometry(1,16,32);
    const p=geometry.attributes.position;
    const profile=new T.CatmullRomCurve3(sections.map(([x,y,z])=>new T.Vector3(x,y,z)));
    const widths=new T.CatmullRomCurve3(sections.map(a=>new T.Vector3(a[3],a[4],0)));
    for(let i=0;i<p.count;i++){
      const t=Math.floor(i/17)/32, a=-i%17*Math.PI/8;
      const point=profile.getPoint(t), r=widths.getPoint(t);
      p.setXYZ(i,point.x,point.y+r.x*Math.cos(a),point.z+r.y*Math.sin(a)+.029);
    }
    geometry.computeVertexNormals();
    // Weld lighting along the periodic seam and close each tapered tip.
    const normals=geometry.attributes.normal;
    for(let row=0;row<=32;row++){
      const start=17*row;
      const tip=row===0 || row===32;
      const indices=tip ? Array.from({length:17},(_,i)=>start+i) : [start,start+16];
      const n=new T.Vector3();
      for(const i of indices) n.add(new T.Vector3().fromBufferAttribute(normals,i));
      n.normalize();
      for(const i of indices) normals.setXYZ(i,n.x,n.y,n.z);
    }
    add(parent,new T.Mesh(geometry,mat));
  }
  function eye(s){
    const face=group(headGroup,.288*s,-.045,.45);
    face.rotation.y=s*.32;
    oval(face,seam,0,0,-.015,.296,.306,.104);
    oval(face,white,0,.004,0,.29,.30,.104);
    const eyeSocket=group(face,0,-.01,.098);
    oval(eyeSocket,dark,0,0,-.015,.18,.191,.054);
    oval(eyeSocket,cyanIrisMat,0,-.003,.008,.155,.164,.043);
    const pupilGroup=group(eyeSocket);
    oval(pupilGroup,glass,0,.011,.032,.133,.139,.05);
    oval(pupilGroup,shine,.052,.073,.076,.031,.031,.012);
    oval(pupilGroup,pearl,-.066,-.061,.07,.012,.012,.006);
    const tuft=group(headGroup,0,.153,0);
    tuft.scale.x=s;
    earTufts.push(tuft);
    plume(tuft,blue,[[.059,0,.554,0,0],[.16,.092,.542,.035,.042],[.34,.154,.47,.067,.069],
      [.525,.217,.342,.093,.079],[.609,.309,.278,.054,.055],[.625,.388,.224,0,0]]);
    plume(tuft,blue,[[.19,.087,.5,0,0],[.38,.137,.459,.04,.064],[.556,.161,.337,.055,.062],[.65,.224,.267,0,0]]);
    plume(tuft,white,[[.065,.009,.566,0,0],[.168,.123,.565,.022,.025],[.344,.207,.503,.04,.045],
      [.516,.284,.395,.042,.03],[.622,.389,.236,0,0]]);
    return {eyeSocket,pupilGroup};
  }
  const leftEye=eye(-1),rightEye=eye(1);
  const lowerBeak=group(headGroup,0,-.23,.554);
  oval(lowerBeak,blue,0,-.071,.049,.089,.062,.083);
  oval(lowerBeak,dark,0,-.044,.068,.093,.039,.087);
  const bill=oval(headGroup,blue,0,-.197,.607,.108,.103,.139);
  const billGeo=bill.geometry=sphere.clone();
  const bp=billGeo.attributes.position;
  for(let i=0;i<bp.count;i++){
    const x=bp.getX(i),y=bp.getY(i),z=bp.getZ(i);
    bp.setXYZ(i,x*(1-.45*y),y-.62*z+.41*Math.abs(x),z);
  }
  smoothPoles(billGeo,32);
  for(const s of [-1,1]) oval(headGroup,dark,.043*s,-.182,.7,.009,.015,.009);

  oval(root,dark,0,-.055,0,.296,.05,.301);
  oval(root,pearl,0,-.405,0,.495,.444,.423);
  for(const s of [-1,1]){
    for(let row=2;row>=0;row--){
      const count=row===1?4:3;
      for(let j=0;j<count;j++){
        const x=(j-(count-1)/2)*.177, y=-.21-.141*row;
        const z=.423*Math.sqrt(1-(x/.495)**2-((y+.405)/.444)**2);
        const feather=oval(root,white,x,y,s*(z+.006),.114,.157,.05);
        feather.rotation.order="YXZ";
        feather.rotation.y=(s===1?0:Math.PI)+s*x*1.92;
        feather.rotation.x=-.49+row*.25;
      }
    }
    oval(root,white,s*.224,-.78,0,.168,.135,.173);
    oval(root,dark,s*.25,-.923,0,.092,.102,.084);
    oval(root,white,s*.26,-1.018,.053,.174,.078,.207);
    for(const t of [-1,0,1]){
      oval(root,blue,s*.26+t*.112,-1.037,.206-.032*Math.abs(t),.058,.061,.128).rotation.y=t*.21;
    }
  }
  for(const s of [-1,0,1]) oval(root,white,s*.093,-.717,-.439,.086,.226,.054,-s*.18).rotation.x=.99;
  const shield=new T.Shape();
  shield.moveTo(0,.088);shield.lineTo(.086,.056);shield.quadraticCurveTo(.09,-.055,0,-.094);
  shield.quadraticCurveTo(-.09,-.055,-.086,.056);shield.closePath();
  const badge=new T.ExtrudeGeometry(shield,{depth:.01,bevelThickness:.008,bevelSize:.006,bevelSegments:3});
  for(const [mat,k,z] of [[white,1.48,.459],[blue,1,.486],[azure,.75,.507]]){
    add(root,new T.Mesh(badge,mat),0,-.258,z).scale.setScalar(k);
  }
  function wing(s){
    const pivot=group(root,s*.479,-.181,0);
    oval(pivot,dark,0,0,0,.101,.104,.113);
    const arm=group(pivot);
    arm.rotation.z=s*.40;
    for(let i=-1;i<=1;i++){
      const length=.417-.039*Math.abs(i);
      oval(arm,blue,i*.085,-length,.025+i*.058,.06,.167,.076,i*.24);
      oval(arm,white,i*.067,-.215,.012+i*.059,.068,.156,.102,i*.17);
    }
    oval(arm,white,0,-.059,0,.145,.164,.149);
    oval(arm,blue,s*.109,-.024,.068,.03,.057,.056,-s*.38);
    return pivot;
  }
  const leftWing=wing(-1),rightWing=wing(1);
  const checkGroup=group(root,-.899,.21,.1);
  stroke(checkGroup,blue,.033,[[-.103,.003,0],[-.036,-.063,0],[.101,.102,0]]);
  checkGroup.scale.setScalar(.001);
  const rig={headGroup,leftWing,rightWing,lowerBeak,antennaGroup,checkGroup};
  for(const [name,node] of Object.entries(rig)) node.name=name;
  leftEye.eyeSocket.name="leftEye";rightEye.eyeSocket.name="rightEye";
  return {root,...rig,leftEye,rightEye,earTufts,earCups,cyanIrisMat,violetMat,
    dispose(){
      const assets=new Set();
      root.traverse(node=>{if(node.isMesh){assets.add(node.geometry);assets.add(node.material)}});
      assets.forEach(asset=>asset.dispose());
    }};
}




