import { writeFile } from "node:fs/promises";
import * as THREE from "three";
import { GLTFExporter } from "three/addons/exporters/GLTFExporter.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { buildStylizedEvi } from "../src/evi/shared/eviOwl.js";

// The binary exporter reads its in-memory blobs using the browser FileReader API.
globalThis.FileReader ??= class {
  async readAsArrayBuffer(blob) {
    this.result = await blob.arrayBuffer();
    this.onloadend();
  }
};
const owl = buildStylizedEvi(THREE);
const {root} = owl;
function turn(node, axis, angles, duration) {
  const times = angles.map((_, i) => duration * i / (angles.length - 1));
  const values = angles.flatMap(angle => {
    const rotation = new THREE.Euler();
    rotation[axis] = angle;
    return new THREE.Quaternion().setFromEuler(rotation).toArray();
  });
  return new THREE.QuaternionKeyframeTrack(node + ".quaternion", times, values);
}
const clip = (name,...tracks) => new THREE.AnimationClip(name,-1,tracks);
const animations = [
  clip("Idle", turn("headGroup","z",[0,.045,0,-.045,0],4),
    ...["leftEye","rightEye"].map(name=>new THREE.VectorKeyframeTrack(name+".scale",
      [0,2.6,2.69,2.8,4],[1,1,1, 1,1,1, 1,.08,1, 1,1,1, 1,1,1]))),
  clip("Wave",turn("rightWing","z",[0,1.5,2.08,1.58,2.08,1.58,2.08,1.5,0],2.4)),
  clip("Listen",turn("headGroup","z",[-.08,-.16,-.08],2.5)),
  clip("Talk",turn("lowerBeak","x",[0,.48,.1,.62,0,.34,0],.96)),
  clip("Think",turn("headGroup","y",[0,.24,0,-.24,0],3.2)),
  clip("Complete",turn("leftWing","z",[0,-1.45,-1.45,-1.45,0],2),
    turn("rightWing","z",[0,1.56,1.56,1.56,0],2),
    new THREE.VectorKeyframeTrack("checkGroup.scale",[0,.42,1.58,2],
      [.001,.001,.001,1,1,1,1,1,1,.001,.001,.001])),
];
const data = await new GLTFExporter().parseAsync(root,{binary:true,animations});
const loaded = await new GLTFLoader().parseAsync(data,"");
for (const animation of loaded.animations) {
  for (const track of animation.tracks) {
    if(!loaded.scene.getObjectByName(track.name.split(".")[0])) throw Error(track.name);
  }
}
if (loaded.animations.length !== animations.length) throw Error("Missing clips");
await writeFile(new URL("../src/public/assets/evi/evi.glb",import.meta.url),new Uint8Array(data));
console.log(data.byteLength,loaded.animations.map(a=>a.name));
owl.dispose();
