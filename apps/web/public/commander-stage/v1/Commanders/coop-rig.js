// 灯位使用 SC2 场景坐标（Z 向上）；颜色是 lobbyLights 直接送入着色器的线性 RGB。
export function coopLamps(settings, id) {
    const { shot, lights } = settings;
    const [cx, cy, floor] = shot.position;
    // 镜头穿过角色所在纵深时的高度，作为三盏灯共同照向的胸肩区域。
    const depth = (cy - shot.eye[1]) / (shot.target[1] - shot.eye[1]);
    const focusZ = shot.eye[2] + depth * (shot.target[2] - shot.eye[2]);
    const spot = (name, rgb, intensity, specIntensity, shadow) => {
        const authored = lights.find(light => light.name === name);
        const [x, y, z] = authored.position;
        const rim = name === 'Rim';
        // 主灯和填充灯对调左右，给画面左侧行星的蓝色侧逆光留出完整暗面。
        const position = [rim ? x : 2 * cx - x, rim ? Math.max(y, cy + 0.68) : y, z];
        const dx = cx - position[0], dy = cy - position[1];
        const dz = Math.max(floor, focusZ) - position[2];
        const distance = Math.hypot(dx, dy, dz);
        // 反解 lobbyLights 的两轴朝向。旋转角用度，hotspot / falloff 用弧度。
        const deg = 180 / Math.PI;
        return {
            ...authored, position,
            rotation: [Math.atan2(dy, -dz) * deg, -Math.asin(dx / distance) * deg, 0],
            rgb, specular: [...rgb], intensity, specIntensity, shadow,
            hotspot: rim ? 0.30 : 0.37, falloff: rim ? 0.62 : 0.76,
            near: distance, far: distance + 0.85 * shot.scale[2],
            start: 0, end: Infinity, curves: {},
        };
    };
    const darkArmor = id === 'raynor';
    const fill = id === 'abathur' ? 1.24 : id === 'dehaka' ? 0.85 : darkArmor ? 0.65 : 0.48;
    return [
        spot('Key', [1, 0.86, 0.70], darkArmor ? 4.1 : 3.4, darkArmor ? 4.2 : 2.5, true),
        spot('Fill', [0.60, 0.79, 1], fill, 0.18, false),
        spot('Rim', [0.16, 0.48, 1], 2.0, 3.6, true),
    ];
}
