import * as THREE from 'three';
function selectedResultFace(face,sources){
 return sources.some(source=>{
  if(source.id===face.id)return true;
  if(!face.normal||!source.normal||!face.triangles.length)return false;
  const normal=new THREE.Vector3(...source.normal),other=new THREE.Vector3(...face.normal);
  if(normal.dot(other)<1-1e-7)return false;
  const point=face.triangles[0].reduce((v,i)=>v.add(new THREE.Vector3(...face.positions[i])),new THREE.Vector3()).divideScalar(3),origin=new THREE.Vector3(...source.descriptor.center);
  if(Math.abs(point.clone().sub(origin).dot(normal))>1e-5)return false;
  return source.triangles.some(ids=>{const triangle=new THREE.Triangle(...ids.map(i=>new THREE.Vector3(...source.positions[i])));return triangle.closestPointToPoint(point,new THREE.Vector3()).distanceTo(point)<1e-5;});
 });
}
export function installCombinePreview({scene,getModel}){
 const group=new THREE.Group();group.name='Combine live preview';scene.add(group);const hidden=new Map();
 function clear(){for(const [material,settings] of hidden)Object.assign(material,settings);hidden.clear();for(const child of [...group.children]){child.material.dispose();if(child.userData.ownedGeometry)child.geometry.dispose();group.remove(child);}}
 function overlay(geometry,color,opacity,matrix,owned=false,lit=false){const mesh=new THREE.Mesh(geometry,new (owned||lit?THREE.MeshStandardMaterial:THREE.MeshBasicMaterial)({...(owned||lit?{roughness:.65}:{}),color,transparent:opacity<1,opacity,depthWrite:opacity===1,side:THREE.DoubleSide,polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2}));mesh.raycast=()=>{};mesh.userData.ownedGeometry=owned;if(matrix){mesh.matrixAutoUpdate=false;mesh.matrix.copy(matrix);}group.add(mesh);}
 function draw(e){clear();const p=e.detail;if(!p?.target)return;const tools=new Set(p.tools||[]),model=getModel();model.updateMatrixWorld(true);
  if(p.rigidTranslation||p.rigidTransform){const transform=p.rigidTransform?new THREE.Matrix4().set(...p.rigidTransform.flat()):new THREE.Matrix4().makeTranslation(...p.rigidTranslation),delta=model.matrixWorld.clone().multiply(transform).multiply(model.matrixWorld.clone().invert());model.traverse(mesh=>{if(!mesh.isMesh||!mesh.visible||mesh.userData.body!==p.target)return;if(!p.preserveTarget){hidden.set(mesh.material,{colorWrite:mesh.material.colorWrite,depthWrite:mesh.material.depthWrite});mesh.material.colorWrite=false;mesh.material.depthWrite=false;}overlay(mesh.geometry,p.resultColor??0x5e8dc6,1,delta.clone().multiply(mesh.matrixWorld),false,true);});return;}
  model.traverse(mesh=>{if(!mesh.isMesh||!mesh.visible||(!tools.has(mesh.userData.body)&&mesh.userData.body!==p.target))return;const tool=tools.has(mesh.userData.body);if(p.view&&p.preserveTarget&&mesh.userData.body===p.target)return;
   if(p.view){hidden.set(mesh.material,{colorWrite:mesh.material.colorWrite,depthWrite:mesh.material.depthWrite});mesh.material.colorWrite=false;mesh.material.depthWrite=false;if(!tool)return;}
   overlay(mesh.geometry,tool&&p.mode==='cut'?0xee7777:tool&&p.mode==='intersect'?0xf1d947:0x3578c8,p.view ? .25 : .38,mesh.matrixWorld);
  });
  if(p.view)for(const face of p.view.faces.filter(f=>(p.resultTargets||[p.target]).includes(f.body))){const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(face.positions.flat(),3));geometry.setIndex(face.triangles.flat());geometry.computeVertexNormals();overlay(geometry,p.resultColor??(selectedResultFace(face,p.selectedFaceSources||[])?0x5e8dc6:0x8c9aaa),1,null,true);}
 }
 document.addEventListener('studio-combine-preview',draw);for(const event of ['studio-combine-close','studio-manual-close','face-extrude-close','cad-command'])document.addEventListener(event,clear);return {clear};
}
