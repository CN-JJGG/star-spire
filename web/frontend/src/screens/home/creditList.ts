/**
 * 制作名单 —— 逐条照抄 slay_theme.py:398-410（show_contributors 的 entries 元组）。
 * Kivy 侧按 LANGUAGE 选 name 或中文/英文描述，这里把两种语言都存下来，渲染时按界面语言取。
 * slay_home.py:208 的「制作」与 slay_theme.py:395 的「感谢参与方」是同一个回调。
 */
export interface Credit {
  nameZh: string;
  nameEn: string;
  descZh: string;
  descEn: string;
}

export const CREDITS: Credit[] = [
  {
    nameZh: "Wangfeng（王枫）",
    nameEn: "Wangfeng",
    descZh: "简体中文本地化作者，与星际尖塔作者",
    descEn: "Simplified Chinese localization author and Slay the StarCraft author.",
  },
  {
    nameZh: "Lammy",
    nameEn: "Lammy",
    descZh: "SlayTheStarCraft Mod的作者，为本Mod提供了基底和技术支持",
    descEn: "Author of the SlayTheStarCraft Mod, providing the foundation and technical support for this mod.",
  },
  {
    nameZh: "fishmaster26",
    nameEn: "fishmaster26",
    descZh: "斯托科夫之心的作者，给予了授权，为本Mod提供了被感染的人类的数据和部分模型，感谢它",
    descEn: "Author of Stukov's Heart; kindly granted permission and provided Infested Terran data and models.",
  },
  {
    nameZh: "HTXL",
    nameEn: "HTXL",
    descZh: "给予了授权，并且以HTXL的Mod学习了部分灵感，感谢HTXL",
    descEn: "Kindly granted permission and inspired parts of this mod.",
  },
  {
    nameZh: "Innerdesert4346",
    nameEn: "Innerdesert4346",
    descZh: "我从他那学习了很多创意和想法，感觉他真的是一个很有想法的创作者。",
    descEn: "Inspired many creative ideas and concepts.",
  },
  {
    nameZh: "塞恩",
    nameEn: "Sion (塞恩)",
    descZh: "在本Mod初期提供了大量的平衡支持，尽管现在我自己也有点平衡不动了",
    descEn: "Provided extensive early balance support for this mod.",
  },
  {
    nameZh: "虾米，GAS，小杰，Miracleman，玉兽，豆泥，jdd，色批龙王等测试群群友",
    nameEn: "Xiami, GAS, Xiaojie, Miracleman, Yushou, Douni, jdd, Sepilongwang & test group members",
    descZh: "为本Mod提供了大量的Bug修复方案，报错，以及测试结果，没有他们我完不成这个Mod",
    descEn: "Provided countless bug fixes, reports, and playtest feedback.",
  },
  {
    nameZh: "JJGG",
    nameEn: "JJGG",
    descZh: "啊啊啊啊啊啊啊啊啊啊绝迹哥哥",
    descEn: "Aaaaaaaaaa Jueji Gege!",
  },
  {
    nameZh: "SC2 Mapster社区的所有人",
    nameEn: "Everyone in the SC2 Mapster Community",
    descZh: "感谢你们提供了各种好看的模型，没有你们就没有当今星际2社区的发展。",
    descEn: "Thank you for all the awesome models that keep the StarCraft II community thriving.",
  },
  {
    nameZh: "SC2 Archipelago 团队",
    nameEn: "SC2 Archipelago Team",
    descZh: "提供基础模组，以及种族替换战役、任务选择界面、特色单位和升级等内容。",
    descEn: "Provided the base mod, race-swapped missions, mission selection UI, unique units and upgrades.",
  },
  {
    nameZh: "Redfrog",
    nameEn: "Redfrog",
    descZh: "创作星际争霸Ⅱ Roguelike 模组，为本作的多项设计提供灵感。",
    descEn: "Created SC2 Roguelike mods that inspired many of this mod’s design choices.",
  },
];
