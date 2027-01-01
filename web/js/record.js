// 导入照片时用的参数：和作品一起保存，以后可以在"属性"里查看。
// 格式和说明见 colornumber/core/import_record.py，改这里时那边也要一起改。

const NUMBERS = {
  grid: [1, 1024], colors: [1, 256], strength: [0, 100],
  brightness: [0, 400], contrast: [0, 400], saturation: [0, 400],
};
const SWITCHES = ["clean", "easy", "ai", "blur"];
const STYLES = ["smooth", "clear", "classic"];

function size(value) {
  const good = Array.isArray(value) && value.length === 2
    && value.every((side) => Number.isInteger(side) && side > 0 && side < 100000);
  return good ? [...value] : null;
}

// 只留下认识的、合理的内容。不是有效的记录时返回 null
export function checkRecord(record) {
  if (!record || typeof record !== "object" || !STYLES.includes(record.style)) return null;
  const result = { style: record.style };
  for (const [name, [low, high]] of Object.entries(NUMBERS)) {
    const value = record[name];
    if (!Number.isInteger(value) || value < low || value > high) return null;
    result[name] = value;
  }
  for (const name of SWITCHES) result[name] = record[name] === true;
  result.crop = size(record.crop);
  result.photo = size(record.photo);
  return result;
}

// 变成一行行要显示的 [名字, 内容]
export function recordRows(record, tr) {
  const text = ([width, height]) => `${width} × ${height}`;
  const onOff = (name) => tr(record[name] ? "on" : "off");
  const rows = [];
  if (record.photo) rows.push([tr("info_photo"), text(record.photo)]);
  rows.push(
    [tr("info_crop"), record.crop ? text(record.crop) : tr("reset_crop")],
    [tr("grid_size"), String(record.grid)],
    [tr("color_count"), String(record.colors)],
    [tr("info_style"), tr(`style_${record.style}`)],
  );
  if (record.style !== "classic") rows.push([tr(record.style === "clear" ? "detail" : "smoothness"), `${record.strength}%`]);
  for (const name of ["brightness", "contrast", "saturation"]) rows.push([tr(name), `${record[name]}%`]);
  rows.push([tr("easy_fill"), onOff("easy")], [tr("clean_stray"), onOff("clean")],
    [tr("ai_assist"), onOff("ai")], [tr("blur_background"), onOff("blur")]);
  return rows;
}
