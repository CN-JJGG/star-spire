// Only highlight quantities in plain text. Preserve markup, references and line breaks.
const quantities = /((?:[+−–-][ \t]*)?\d+(?:,\d{3})*(?:\.\d+)?[ \t]*(?:%|％|军费|晶体矿|水晶|高能瓦斯|瓦斯|补给|人口|分钟|秒|格|点|层|份|次|级|枚|个|名|座|只|架|台|组|倍)|[+−-]\d+(?:\.\d+)?(?![\d.]))/g;
const resources = /(?:军费|晶体矿|水晶|瓦斯|补给|人口|份)$/;
const duration = /(?:分钟|秒)$/;

export function highlightDescription(text: string | null | undefined) {
  if (!text) return text;
  const parts = text.split(quantities);
  if (parts.length === 1) return text;
  return parts.map((part, i) => {
    if (i % 2 === 0) return part;
    const tone = resources.test(part) ? "resource" : duration.test(part) ? "time" : "value";
    return <span key={i} className={'ss-description-' + tone}>{part}</span>;
  });
}
