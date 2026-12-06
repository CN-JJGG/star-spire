/**
 * planet_source(name) —— 照抄 slay_command_ui.py:810-846 的任务→星球贴图映射。
 *
 * WORLD_TEXTURES（:811-831）21 张任务贴图 + PLANET_GROUPS（:801-808，:838-842 拼模板名）
 * 5 组星球 = 26 张图，另有 :844 的冰原特例与 :846 的兜底 planet_trev.png。
 * Kivy 先查 WORLD_TEXTURES 再查分组；这里把两张表压成一张，顺序不影响结果（同一任务名不在两表里）。
 * :844 的四个名字中前三个已在 WORLD_TEXTURES 指向 kaldr（循环先命中），只有 Cold Void 真的走到冰原。
 * 贴图在 slay_assets/planets，前端由后端 /assets 前缀托管（web/backend/slay_web/server.py:27）。
 */

// :810-832 WORLD_TEXTURES：贴图 → 任务名。
const MISSION_PLANET: Record<string, string> = {
  Evacuation: "planetviewagria_diff.png",
  "The Evacuation": "planetviewagria_diff.png",
  "Safe Haven": "planetviewhaven_diffuse2.png",
  "Haven's Fall": "planetviewhaven_diffuse2.png",
  Outbreak: "planetviewmeinhoff_diffuse.png",
  "Smash and Grab": "planetviewmonlyth_diffuse.png",
  "Liberation Day": "planetview_marsaradiffuse2.png",
  "The Outlaws": "planetview_marsaradiffuse2.png",
  "Zero Hour": "planetview_marsaradiffuse2.png",
  "Welcome to the Jungle": "planetview_belshirdiffuse.png",
  Breakout: "planetview_newfolsomdiffuse.png",
  "Ghost of a Chance": "planetview_newfolsomdiffuse.png",
  "Engine of Destruction": "planetview_valhalla_diffuse.png",
  "The Dig": "planetview_xildiffuse.png",
  Cutthroat: "planetviewportzion_diffuse.png",
  "Devil's Playground": "planetviewredstone_diffuse.png",
  "The Great Train Robbery": "planetviewtarsonis.png",
  "The Moebius Factor": "planetviewtyradordiffuse.png",
  "Trouble In Paradise": "planetviewtyradordiffuse.png",
  "Maw of the Void": "planetviewulaan_diffuse.png",
  "Whispers of Doom": "planetviewulaan_diffuse.png",
  "A Sinister Turn": "planetviewzhakuldas_diffuse.png",
  "Harvest of Screams": "planetviewkaldr_diffuse.png",
  "Shoot the Messenger": "planetviewkaldr_diffuse.png",
  "Enemy Within": "planetviewkaldr_diffuse.png",
  "Waking the Ancient": "planetviewzerusgrass_diff.png",
  "The Crucible": "planetviewzerusgrass_diff.png",
  Supreme: "planetviewzerusgrass_diff.png",
  "Gates of Hell": "charplanetviewex1_diffuse.png",
  "Belly of the Beast": "charplanetviewex1_diffuse.png",
  "Shatter the Sky": "charplanetviewex1_diffuse.png",
  "All-In": "charplanetviewex1_diffuse.png",
  Domination: "charplanetviewex1_diffuse.png",
  "Fire in the Sky": "charplanetviewex1_diffuse.png",
  "Old Soldiers": "charplanetviewex1_diffuse.png",
  "Piercing the Shroud": "planetviewcastanar_herodiffuse2.png",
  "Temple of Unification": "smx2_starmap_ui_mission_ulnarplanet_top_diff.png",
  "The Infinite Cycle": "smx2_starmap_ui_mission_ulnarplanet_top_diff.png",
  "Harbinger of Oblivion": "smx2_starmap_ui_mission_ulnarplanet_top_diff.png",
  "The Silent Scream": "smx2_desertplanet_dif.png",
  "A Sudden Strike": "smx2_desertplanet_dif.png",

  // :801-808 PLANET_GROUPS，贴图名按 :840 的模板拼；korhal 例外，用 :841 的 _diff。
  "For Aiur!": "smx2_starmap_ui_mission_aiurplanet_dif.png",
  "The Growing Shadow": "smx2_starmap_ui_mission_aiurplanet_dif.png",
  "The Spear of Adun": "smx2_starmap_ui_mission_aiurplanet_dif.png",
  "Echoes of the Future": "smx2_starmap_ui_mission_aiurplanet_dif.png",
  "Templar's Return": "smx2_starmap_ui_mission_aiurplanet_dif.png",
  "The Host": "smx2_starmap_ui_mission_aiurplanet_dif.png",
  Salvation: "smx2_starmap_ui_mission_aiurplanet_dif.png",
  "Media Blitz": "smx2_starmap_ui_mission_korhalplanet_diff.png",
  Planetfall: "smx2_starmap_ui_mission_korhalplanet_diff.png",
  "Death From Above": "smx2_starmap_ui_mission_korhalplanet_diff.png",
  "The Reckoning": "smx2_starmap_ui_mission_korhalplanet_diff.png",
  "Sky Shield": "smx2_starmap_ui_mission_korhalplanet_diff.png",
  "Brothers in Arms": "smx2_starmap_ui_mission_korhalplanet_diff.png",
  "Amon's Reach": "smx2_starmap_ui_mission_shakurasplanet_dif.png",
  "Last Stand": "smx2_starmap_ui_mission_shakurasplanet_dif.png",
  "Rak'Shir": "smx2_starmap_ui_mission_slaynplanet_dif.png",
  "Steps of the Rite": "smx2_starmap_ui_mission_slaynplanet_dif.png",
  "Forbidden Weapon": "smx2_starmap_ui_mission_glaciousplanet_dif.png",

  // :844-845 冰原特例（前三个名字被上面的 kaldr 先命中，只有 Cold Void 落到这里）。
  "Cold Void": "smx2_starmap_ui_mission_glaciousplanet_icecap_dif.png",
};

/** :846 的兜底。 */
const FALLBACK = "planet_trev.png";

/** :835 剥掉种族后缀再查表。 */
const RACE_SUFFIX = / \((Terran|Zerg|Protoss)\)$/;

/** 任务名/世界名 → 星球贴图 URL。 */
export function planetSource(name: string): string {
  return `/assets/planets/${MISSION_PLANET[name.replace(RACE_SUFFIX, "")] ?? FALLBACK}`;
}
