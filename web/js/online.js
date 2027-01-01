// 在线搜索名画：用维基共享资源（Wikimedia Commons）公开的接口，里面有很多博物馆的藏品照片。
// 只要公有领域或 CC0 的绘画、版画（P6243 表示"这张照片拍的是一件平面艺术作品"）。
//
// 桌面版用的是芝加哥艺术博物馆（core/online.py），但它不让别的网页读取图片，所以网页版换了来源。

const API = "https://commons.wikimedia.org/w/api.php";
const PAGE_SIZE = 24;
const IMAGE_WIDTH = 960;          // 维基只提供固定的几种缩略图宽度，250 和 960 都在里面

export const TOPICS = [
  ["topic_flowers", "flowers"], ["topic_cats", "cat"], ["topic_birds", "bird"],
  ["topic_landscape", "landscape"], ["topic_sea", "sea boat"], ["topic_japan", "japanese woodblock"],
];

// 资料里带着 HTML 标签，只留下文字（DOMParser 不会运行里面的脚本）
function plainText(html = "") {
  return new DOMParser().parseFromString(html, "text/html").body.textContent.replace(/\s+/g, " ").trim();
}

// 返回 {items, more}：作品列表，还有没有下一页。
// 每个作品：{title, details, image（大图网址）, thumbnail（小图网址）, page（介绍页网址）, license}
export async function searchArt(query, page) {
  const words = query.replace(/[:"]/g, " ");         // 冒号和引号在它的搜索里有特殊意思
  const params = new URLSearchParams({
    action: "query", format: "json", formatversion: "2", origin: "*",
    generator: "search", gsrnamespace: "6", gsrlimit: PAGE_SIZE, gsroffset: (page - 1) * PAGE_SIZE,
    gsrsearch: `${words} haswbstatement:P6243 haslicense:unrestricted filemime:image/jpeg`,
    prop: "imageinfo", iiprop: "url|extmetadata", iiurlwidth: IMAGE_WIDTH,
    iiextmetadatafilter: "ObjectName|Artist|DateTimeOriginal|LicenseShortName", iiextmetadatalanguage: "en",
  });
  const response = await fetch(`${API}?${params}`);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const result = await response.json();
  if (result.error) throw new Error(result.error.info);
  const pages = (result.query?.pages || []).sort((a, b) => a.index - b.index);
  const items = pages.filter((item) => item.imageinfo?.[0]?.thumburl).map((item) => {
    const info = item.imageinfo[0];
    const data = (name) => plainText(info.extmetadata?.[name]?.value);
    const fileName = item.title.replace(/^File:/, "").replace(/\.\w+$/, "");
    return {
      title: (data("ObjectName") || fileName).slice(0, 120),
      details: [data("Artist"), data("DateTimeOriginal")].filter(Boolean).join(", ").slice(0, 160),
      image: info.thumburl,
      thumbnail: info.thumburl.replace(`/${IMAGE_WIDTH}px-`, "/250px-"),
      page: info.descriptionurl,
      license: data("LicenseShortName"),
    };
  });
  return { items, more: Boolean(result.continue) };
}
