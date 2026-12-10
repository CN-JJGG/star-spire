/**
 * HomeMenu.cs:125-138 —— 制作名单（逐条照抄，中英文各一份）。
 * 名字与说明的配色、字号由 panels 里的样式决定（HomeMenu.cs:139-149）。
 */
export interface CreditEntry {
  name: string;
  nameEn: string;
  desc: string;
  descEn: string;
  /** HomeMenu.cs:146 —— Lead 用加粗 + #F6D27A，其余 #7AE2FF。 */
  lead: boolean;
}

export const CREDITS: CreditEntry[] = [
  {
    name: "Wangfeng（王枫）",
    nameEn: "Wangfeng",
    desc: "简体中文本地化作者，与星际尖塔作者",
    descEn: "Simplified Chinese localization author and Slay the StarCraft author.",
    lead: true,
  },
  {
    name: "Lammy",
    nameEn: "Lammy",
    desc: "SlayTheStarCraft Mod的作者，为本Mod提供了基底和技术支持",
    descEn: "Author of the SlayTheStarCraft Mod, providing the foundation and technical support for this mod.",
    lead: true,
  },
  {
    name: "唐天",
    nameEn: "Tang Tian",
    desc: "负责前端的大幅重置与美学设计",
    descEn: "Led the major frontend overhaul and visual design.",
    lead: false,
  },
  {
    name: "fishmaster26",
    nameEn: "fishmaster26",
    desc: "斯托科夫之心的作者，给予了授权，为本Mod提供了被感染的人类的数据和部分模型，感谢它",
    descEn: "Author of Stukov's Heart; kindly granted permission and provided Infested Terran data and models.",
    lead: false,
  },
  {
    name: "HTXL",
    nameEn: "HTXL",
    desc: "给予了授权，并且以HTXL的Mod学习了部分灵感，感谢HTXL",
    descEn: "Kindly granted permission and inspired parts of this mod.",
    lead: false,
  },
  {
    name: "Innerdesert4346",
    nameEn: "Innerdesert4346",
    desc: "我从他那学习了很多创意和想法，感觉他真的是一个很有想法的创作者。",
    descEn: "Inspired many creative ideas and concepts.",
    lead: false,
  },
  {
    name: "塞恩",
    nameEn: "Sion (塞恩)",
    desc: "在本Mod初期提供了大量的平衡支持，尽管现在我自己也有点平衡不动了",
    descEn: "Provided extensive early balance support for this mod.",
    lead: false,
  },
  {
    name: "虾米，GAS，小杰，Miracleman，玉兽，豆泥，jdd，色批龙王等测试群群友",
    nameEn: "Xiami, GAS, Xiaojie, Miracleman, Yushou, Douni, jdd, Sepilongwang & test group members",
    desc: "为本Mod提供了大量的Bug修复方案，报错，以及测试结果，没有他们我完不成这个Mod",
    descEn: "Provided countless bug fixes, reports, and playtest feedback.",
    lead: false,
  },
  {
    name: "JJGG",
    nameEn: "JJGG",
    desc: "啊啊啊啊啊啊啊啊啊啊绝迹哥哥",
    descEn: "Aaaaaaaaaa Jueji Gege!",
    lead: false,
  },
  {
    name: "Dave、AlleyVsc、WingedArchon、Eyeser 等创作者",
    nameEn: "Dave, AlleyVsc, WingedArchon, Eyeser, and other creators",
    desc: "感谢各位为星际争霸Ⅱ社区分享模型和美术资源。",
    descEn: "Thank you for sharing models and art assets with the StarCraft II community.",
    lead: false,
  },
  {
    name: "SC2 Mapster社区的所有人",
    nameEn: "Everyone in the SC2 Mapster Community",
    desc: "感谢你们提供了各种好看的模型，没有你们就没有当今星际2社区的发展。",
    descEn: "Thank you for all the awesome models that keep the StarCraft II community thriving.",
    lead: false,
  },
  {
    name: "SC2 Archipelago 团队",
    nameEn: "SC2 Archipelago team",
    desc: "基础模组、种族替换战役、任务界面、单位与升级。",
    descEn: "Base mod, race-swapped campaigns, mission interface, units and upgrades.",
    lead: false,
  },
  {
    name: "Redfrog",
    nameEn: "Redfrog",
    desc: "星际争霸Ⅱ Roguelike 模组及玩法设计灵感。",
    descEn: "StarCraft II roguelike inspiration.",
    lead: false,
  },
];
