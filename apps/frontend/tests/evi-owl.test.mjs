import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { buildStylizedEvi } from "../src/evi/shared/eviOwl.js";

test("Evi geometry stays finite and waving fits the camera", () => {
  const owl = buildStylizedEvi(THREE);
  try {
    owl.root.traverse(node => {
      if (!node.isMesh) return;
      const {normal, position} = node.geometry.attributes;
      assert.ok(position.array.every(Number.isFinite));
      for (let i = 0; i < normal.count; i++) {
        const length = new THREE.Vector3().fromBufferAttribute(normal,i).length();
        assert.ok(Math.abs(length - 1) < .001);
      }
    });
    for (const angle of [0,1.53,1.81,2.09]) {
      owl.rightWing.rotation.z = angle;
      const bounds = new THREE.Box3().setFromObject(owl.root,true);
      assert.ok(bounds.min.x > -1.36 && bounds.max.x < 1.36);
      assert.ok(bounds.max.y + .06 < 1.429 && bounds.min.y > -1.291);
    }
  } finally { owl.dispose(); }
});

test("Exported Evi has six playable motions bound to real joints", async () => {
  const data = await readFile(new URL("../src/public/assets/evi/evi.glb",import.meta.url));
  const {scene,animations} = await new GLTFLoader().parseAsync(
    data.buffer.slice(data.byteOffset,data.byteOffset+data.length),"");
  assert.deepEqual(animations.map(a=>a.name),["Idle","Wave","Listen","Talk","Think","Complete"]);
  const mixer = new THREE.AnimationMixer(scene);
  for (const clip of animations) {
    assert.ok(clip.validate());
    for (const track of clip.tracks) assert.ok(scene.getObjectByName(track.name.split(".")[0]));
    mixer.clipAction(clip).play();
    mixer.update(clip.duration*.5);
    if (clip.name==="Wave") assert.ok(scene.getObjectByName("rightWing").rotation.z > 1);
    if (clip.name==="Complete") assert.equal(scene.getObjectByName("checkGroup").scale.x,1);
    mixer.stopAllAction();
  }
});
