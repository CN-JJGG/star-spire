// Frame the complete all-pose world bounds. Call when selecting an actor or resizing its viewport.
export function fitCamera(camera, shot, bounds, aspect) {
    if (!(aspect > 0 && Number.isFinite(aspect))) throw new RangeError('Camera aspect must be finite and positive');
    if (!camera.isPerspectiveCamera) throw new TypeError('A perspective camera is required');
    const {min, max} = bounds;
    if (!min.every((v,i) => Number.isFinite(v) && Number.isFinite(max[i]) && max[i] > v)) {
        throw new RangeError('Invalid commander world bounds');
    }
    // The authored cutscene specifies a horizontal FOV on a 16:9 frame.
    const tanY = Math.tan(shot.fov * Math.PI / 360) * 9 / 16;
    const tanX = tanY * aspect;
    const frameFill = 0.90; // at least 5% of viewport on each edge
    const vec = (x,y,z) => camera.position.clone().set(x,y,z);
    const stage = ([x,y,z]) => vec(x,z,-y);
    const forward = stage(shot.target).sub(stage(shot.eye)).normalize();
    camera.up.set(0,1,0);
    const right = forward.clone().cross(camera.up).normalize();
    const up = right.clone().cross(forward).normalize();
    const center = vec(...min).add(vec(...max)).multiplyScalar(0.5);
    let distance = 0, minDepth = Infinity, maxDepth = -Infinity;
    for (const x of [min[0],max[0]]) for (const y of [min[1],max[1]]) for (const z of [min[2],max[2]]) {
        const offset = vec(x,y,z).sub(center), depth = offset.dot(forward);
        const lateral = Math.max(Math.abs(offset.dot(right))/tanX, Math.abs(offset.dot(up))/tanY);
        distance = Math.max(distance, lateral/frameFill - depth);
        minDepth = Math.min(minDepth, depth);
        maxDepth = Math.max(maxDepth, depth);
    }
    distance = Math.max(distance, 0.02-minDepth);
    camera.position.copy(center).addScaledVector(forward,-distance);
    camera.lookAt(center);
    camera.near = Math.max(0.001,(distance+minDepth)*0.9);
    camera.far = (distance+maxDepth)*1.1;
    camera.aspect = aspect;
    camera.zoom = 1;
    camera.fov = 2*Math.atan(tanY)*180/Math.PI;
    camera.filmOffset = 0;
    if (camera.view?.enabled) camera.clearViewOffset();
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
}
