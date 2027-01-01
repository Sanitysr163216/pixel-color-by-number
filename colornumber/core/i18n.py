"""
界面文字的中英文翻译。

用法：tr("undo", "zh") → "撤销"；tr("undo", "en") → "Undo"。
文字里可以有 {占位符}，用关键字参数填进去：
tr("percent_done", "zh", percent=40) → "已完成 40%"
"""

import sys

LANGUAGES = ("zh", "en")

# 不同系统上按键的叫法。界面文字里写 {cmd}、{alt}、{fullscreen}，显示时换成这里的名字。
if sys.platform == "darwin":
    KEY_NAMES = {"cmd": "Cmd", "alt": "Option", "fullscreen": "Ctrl+Cmd+F / F11"}
else:
    KEY_NAMES = {"cmd": "Ctrl", "alt": "Alt", "fullscreen": "F11"}

STRINGS = {
    # 通用
    "app_title": {"zh": "Color Number 数字填色", "en": "Color Number"},
    "ok": {"zh": "确定", "en": "OK"},
    "cancel": {"zh": "取消", "en": "Cancel"},
    "back": {"zh": "返回", "en": "Back"},
    "close": {"zh": "关闭", "en": "Close"},
    "version": {"zh": "版本 {version}", "en": "Version {version}"},
    "delete": {"zh": "删除", "en": "Delete"},
    "continue": {"zh": "继续", "en": "Continue"},

    # 同步（电脑版和手机版共用）
    "sync_title": {"zh": "用 GitHub 同步", "en": "Sync with GitHub"},
    "sync_about": {"zh": "在手机和电脑上接着填同一幅作品。作品存在你自己的 GitHub 私密仓库里。",
                   "en": "Continue the same works on your phone and computer. They are stored in your own private GitHub repository."},
    "sync_token": {"zh": "粘贴 GitHub 密钥", "en": "Paste your GitHub token"},
    "sync_connect": {"zh": "连接", "en": "Connect"},
    "sync_guide": {"zh": "怎么设置？", "en": "How to set up"},
    "sync_guide_url": {"zh": "https://github.com/Sanitysr163216/pixel-color-by-number/blob/main/docs/SYNC.zh-CN.md",
                       "en": "https://github.com/Sanitysr163216/pixel-color-by-number/blob/main/docs/SYNC.md"},
    "sync_account": {"zh": "已连接：{login}", "en": "Connected as {login}"},
    "sync_now": {"zh": "立即同步", "en": "Sync now"},
    "sync_disconnect": {"zh": "断开", "en": "Disconnect"},
    "sync_confirm_disconnect": {"zh": "断开后这台设备不再同步。作品会留在这里，也会留在 GitHub 上。",
                                "en": "This device will stop syncing. Your works stay here and on GitHub."},
    "sync_running": {"zh": "正在同步…", "en": "Syncing…"},
    "sync_done": {"zh": "已同步，{time}", "en": "Synced at {time}"},
    "sync_failed_some": {"zh": "（{count} 个作品没同步成，下次再试）", "en": "({count} not synced, will try again)"},
    "sync_copy_name": {"zh": "{name}（副本）", "en": "{name} (copy)"},
    "sync_error_offline": {"zh": "连不上 GitHub，有网络时会再试。", "en": "Can't reach GitHub. It will try again when you are online."},
    "sync_error_token": {"zh": "密钥不对或已经过期。请重新创建一个，断开后再连接。",
                         "en": "The token is wrong or has expired. Create a new one, then connect again."},
    "sync_error_repo": {"zh": "找不到仓库 color-number-sync。请检查名字，以及密钥能不能访问它。",
                        "en": "Can't find the repository color-number-sync. Check its name and that the token can access it."},
    "sync_error_public": {"zh": "这个仓库是公开的，别人能看到你的作品。请先在 GitHub 上把它改成私密（Private）。",
                          "en": "This repository is public, so others could see your works. Make it private on GitHub first."},
    "sync_error_permission": {"zh": "密钥没有写入权限。创建时 Contents 要选 Read and write。",
                              "en": "The token can't write. Set Contents to Read and write when you create it."},
    "sync_error_busy": {"zh": "同步得太频繁，GitHub 让我们等一会儿。", "en": "GitHub asks us to wait a while. It will try again later."},
    "sync_error_server": {"zh": "GitHub 出了点问题，稍后会再试。", "en": "GitHub had a problem. It will try again later."},
    "sync_error_browser": {"zh": "浏览器太旧，不能同步。请更新系统（iPhone 需要 iOS 16.4 以上）。",
                           "en": "This browser is too old to sync. Please update it (iPhone needs iOS 16.4 or later)."},

    # 首页
    "library": {"zh": "图库", "en": "Library"},
    "my_works": {"zh": "我的作品", "en": "My Works"},
    "import_photo": {"zh": "导入照片", "en": "Import Photo"},
    "settings": {"zh": "设置", "en": "Settings"},
    "filter_all": {"zh": "全部", "en": "All"},
    "filter_in_progress": {"zh": "进行中", "en": "In Progress"},
    "filter_completed": {"zh": "已完成", "en": "Completed"},
    "no_works": {"zh": "还没有作品。从图库挑一张，或者导入一张照片吧！",
                 "en": "No works yet. Pick one from the library or import a photo!"},
    "percent_done": {"zh": "已完成 {percent}%", "en": "{percent}% done"},
    "completed": {"zh": "已完成", "en": "Completed"},
    "not_started": {"zh": "未开始", "en": "Not started"},
    "restart": {"zh": "重新开始", "en": "Restart"},
    "rename": {"zh": "重命名", "en": "Rename"},
    "open_picture": {"zh": "开始填色", "en": "Start Coloring"},
    "hide": {"zh": "隐藏", "en": "Hide"},
    "unhide": {"zh": "取消隐藏", "en": "Unhide"},
    "show_hidden": {"zh": "显示已隐藏（{count}）", "en": "Show hidden ({count})"},
    "export": {"zh": "导出", "en": "Export"},
    "confirm_restart": {"zh": "确定要清空「{name}」的进度、从头开始吗？",
                        "en": "Clear all progress of \"{name}\" and start over?"},
    "confirm_delete": {"zh": "确定要删除「{name}」吗？删除后无法恢复。",
                       "en": "Delete \"{name}\"? This cannot be undone."},
    "drop_hint": {"zh": "也可以把照片直接拖进窗口", "en": "You can also drag a photo into the window"},

    # 图库里图片的名字
    "library_mushroom": {"zh": "蘑菇", "en": "Mushroom"},
    "library_cat": {"zh": "橘猫", "en": "Ginger Cat"},
    "library_strawberry": {"zh": "草莓", "en": "Strawberry"},
    "library_ice_cream": {"zh": "冰淇淋", "en": "Ice Cream"},
    "library_house": {"zh": "小房子", "en": "Little House"},
    "library_cactus": {"zh": "仙人掌", "en": "Cactus"},
    "library_fish": {"zh": "小丑鱼", "en": "Clownfish"},
    "library_sunset": {"zh": "湖边日落", "en": "Lake Sunset"},
    "library_penguin": {"zh": "企鹅", "en": "Penguin"},
    "library_fox": {"zh": "小狐狸", "en": "Little Fox"},
    "library_ladybug": {"zh": "瓢虫", "en": "Ladybug"},
    "library_whale": {"zh": "鲸鱼", "en": "Whale"},
    "library_watermelon": {"zh": "西瓜", "en": "Watermelon"},
    "library_donut": {"zh": "甜甜圈", "en": "Donut"},
    "library_cupcake": {"zh": "纸杯蛋糕", "en": "Cupcake"},
    "library_avocado": {"zh": "牛油果", "en": "Avocado"},
    "library_coffee": {"zh": "一杯咖啡", "en": "Cup of Coffee"},
    "library_sunflower": {"zh": "向日葵", "en": "Sunflower"},
    "library_rainbow": {"zh": "彩虹", "en": "Rainbow"},
    "library_night": {"zh": "星空湖畔", "en": "Starry Lake"},
    "library_blossom": {"zh": "樱花树", "en": "Cherry Blossom"},
    "library_balloon": {"zh": "热气球", "en": "Hot Air Balloon"},
    "library_rocket": {"zh": "火箭", "en": "Rocket"},
    "library_lighthouse": {"zh": "灯塔", "en": "Lighthouse"},
    "category_all": {"zh": "全部", "en": "All"},
    "category_animals": {"zh": "动物", "en": "Animals"},
    "category_food": {"zh": "美食", "en": "Food"},
    "category_nature": {"zh": "自然", "en": "Nature"},
    "category_things": {"zh": "物品", "en": "Things"},

    # 在线图库
    "online_gallery": {"zh": "名画", "en": "Art"},
    "art_builtin": {"zh": "内置名画（不用联网）", "en": "Built-in (offline)"},
    "art_builtin_credit": {"zh": "内置名画来自大都会艺术博物馆（CC0）和国立故宫博物院（台北，CC BY 4.0）。点一幅画可以看完整的署名。",
                           "en": "Built-in art from The Metropolitan Museum of Art (CC0) and the National Palace Museum, "
                                 "Taipei (CC BY 4.0). Tap a picture for its full credit."},
    "art_license_met": {"zh": "大都会艺术博物馆开放资料，公有领域（CC0），可以自由使用。",
                        "en": "The Met Open Access, public domain (CC0), free to use."},
    "art_license_npm": {"zh": "国立故宫博物院开放资料，CC BY 4.0：可以自由使用，但要像上面这样署名。",
                        "en": "National Palace Museum Open Data, CC BY 4.0: free to use with the credit line above."},
    "art_east": {"zh": "东方", "en": "East"},
    "art_west": {"zh": "西方", "en": "West"},
    "art_source": {"zh": "在博物馆网站上查看", "en": "View on the museum's website"},
    "art_changes": {"zh": "游戏里的图已缩小（部分裁掉了照片边上的色卡），做成填色图时会再转换成像素画。",
                    "en": "The game's copy is resized (some are cropped to remove color charts) and is converted to pixel art."},
    "online_search_hint": {"zh": "用英文搜索，比如 cat、flowers、mountain",
                           "en": "Search, e.g. cat, flowers, mountain"},
    "search": {"zh": "搜索", "en": "Search"},
    "topic_flowers": {"zh": "花", "en": "Flowers"},
    "topic_cats": {"zh": "猫", "en": "Cats"},
    "topic_birds": {"zh": "鸟", "en": "Birds"},
    "topic_landscape": {"zh": "风景", "en": "Landscapes"},
    "topic_sea": {"zh": "海和船", "en": "Sea & Boats"},
    "topic_japan": {"zh": "日本浮世绘", "en": "Japanese Prints"},
    "online_loading": {"zh": "正在加载……", "en": "Loading…"},
    "online_no_results": {"zh": "没有找到，换个词试试（用英文搜索）。",
                          "en": "Nothing found. Try another word."},
    "online_error": {"zh": "连不上博物馆的服务器，请检查网络后再试。",
                     "en": "Can't reach the museum's server. Check your internet connection and try again."},
    "online_load_more": {"zh": "加载更多", "en": "Load More"},
    "online_credit": {"zh": "名画来自芝加哥艺术博物馆，都属于公有领域（CC0），可以自由使用。",
                      "en": "Artworks from the Art Institute of Chicago, all in the public domain (CC0)."},
    "online_public_domain": {"zh": "公有领域（CC0），可以自由使用", "en": "Public domain (CC0), free to use"},
    "online_use": {"zh": "做成填色图", "en": "Use This Picture"},
    "online_downloading": {"zh": "正在下载……", "en": "Downloading…"},

    # 填色页面
    "undo": {"zh": "撤销", "en": "Undo"},
    "redo": {"zh": "重画", "en": "Redo"},
    "brush_size": {"zh": "笔刷大小", "en": "Brush size"},
    "hint": {"zh": "提示", "en": "Hint"},
    "finished_menu": {"zh": "导出…", "en": "Export…"},
    "tool_brush": {"zh": "画笔", "en": "Brush"},
    "tool_wand": {"zh": "魔棒", "en": "Wand"},
    "tool_bucket": {"zh": "油漆桶", "en": "Bucket"},
    "bucket_hint": {"zh": "长按：全部填完", "en": "Hold: fill all"},
    "fill_all": {"zh": "一键填完", "en": "Fill All"},
    "confirm_fill_all": {"zh": "要一键填完剩下的 {cells} 格吗？填完后可以撤销。",
                         "en": "Fill the remaining {cells} cells at once? You can undo it afterwards."},
    "tool_move": {"zh": "移动", "en": "Move"},
    "fit_view": {"zh": "全图", "en": "Fit"},
    "progress": {"zh": "{percent}%", "en": "{percent}%"},
    "section_tools": {"zh": "工具", "en": "Tools"},
    "section_fill": {"zh": "填充", "en": "Fill"},
    "section_view": {"zh": "视图", "en": "View"},
    "shortcuts": {"zh": "快捷键", "en": "Shortcuts"},
    # 快捷键列表：每行是"按键<Tab>作用"
    "shortcut_list": {
        "zh": "点击或拖动\t填色\n"
              "B / W / M\t画笔 / 魔棒 / 移动\n"
              "[  ]\t笔刷变小 / 变大\n"
              "{alt} + 点击\t吸取格子的颜色\n"
              "{cmd}+Z / {cmd}+Shift+Z\t撤销 / 重画撤销的笔画\n"
              "H\t提示一个没填的格子\n"
              "按住油漆桶\t填完整张图\n"
              "双指捏合、滚轮\t缩放\n"
              "{cmd} + 滚动、+ / -\t缩放\n"
              "双指滑动、右键拖动\t移动画面\n"
              "按住空格拖动、方向键\t移动画面\n"
              "0\t显示全图\n"
              "{fullscreen}\t全屏",
        "en": "Click or drag\tPaint\n"
              "B / W / M\tBrush / Wand / Move\n"
              "[  ]\tSmaller / larger brush\n"
              "{alt} + click\tPick a cell's color\n"
              "{cmd}+Z / {cmd}+Shift+Z\tUndo / redo\n"
              "H\tHint an unfilled cell\n"
              "Hold the bucket\tFill everything\n"
              "Pinch, mouse wheel\tZoom\n"
              "{cmd} + scroll, + / -\tZoom\n"
              "2-finger swipe, right-drag\tPan\n"
              "Space + drag, arrow keys\tPan\n"
              "0\tFit to window\n"
              "{fullscreen}\tFull screen",
    },
    "picture_complete": {"zh": "完成啦！", "en": "Finished!"},
    "export_png": {"zh": "导出图片 PNG", "en": "Export PNG"},
    "export_gif": {"zh": "导出动图 GIF", "en": "Export GIF"},
    "export_mp4": {"zh": "导出视频 MP4", "en": "Export MP4"},
    "back_to_gallery": {"zh": "回到作品集", "en": "Back to Gallery"},
    "keep_looking": {"zh": "继续欣赏", "en": "Keep Looking"},
    "replay": {"zh": "再看一遍", "en": "Replay"},
    "exporting": {"zh": "正在导出……", "en": "Exporting…"},
    "exported_to": {"zh": "已保存到：\n{path}", "en": "Saved to:\n{path}"},
    "show_in_finder": {"zh": "在 Finder 中显示", "en": "Show in Finder"},
    "show_in_explorer": {"zh": "在资源管理器中显示", "en": "Show in File Explorer"},
    "export_failed": {"zh": "导出失败：{error}", "en": "Export failed: {error}"},

    # 导入页面
    "choose_photo": {"zh": "选择照片", "en": "Choose Photo"},
    "crop_hint": {"zh": "拖动方框裁剪，拖动四角调整大小",
                  "en": "Drag the box to crop, drag its corners to resize"},
    "reset_crop": {"zh": "不裁剪", "en": "Full Image"},
    "grid_size": {"zh": "格子数（长边）", "en": "Grid size"},
    "color_count": {"zh": "颜色数", "en": "Colors"},
    "brightness": {"zh": "亮度", "en": "Brightness"},
    "contrast": {"zh": "对比度", "en": "Contrast"},
    "saturation": {"zh": "饱和度", "en": "Saturation"},
    "clean_stray": {"zh": "清理杂色点", "en": "Remove specks"},
    "easy_fill": {"zh": "好填", "en": "Easy fill"},
    "properties": {"zh": "属性", "en": "Properties"},
    "info_size": {"zh": "画面大小", "en": "Picture size"},
    "info_size_value": {"zh": "{width} × {height} 格，{colors} 种颜色", "en": "{width} × {height} cells, {colors} colors"},
    "info_created": {"zh": "创建时间", "en": "Created"},
    "info_import": {"zh": "导入时的参数", "en": "Import settings"},
    "info_no_record": {"zh": "没有记录导入参数（旧版本导入的作品，或者图库里的图）",
                       "en": "No import settings recorded (imported with an older version, or from the library)"},
    "info_photo": {"zh": "照片", "en": "Photo"},
    "info_crop": {"zh": "裁剪", "en": "Crop"},
    "info_style": {"zh": "风格", "en": "Style"},
    "skip_replay": {"zh": "连点两下跳过", "en": "Double-tap to skip"},
    "detail": {"zh": "细节", "en": "Detail"},
    "smoothness": {"zh": "平滑度", "en": "Smoothness"},
    "style_smooth": {"zh": "平滑", "en": "Smooth"},
    "style_clear": {"zh": "清晰", "en": "Sharp"},
    "style_classic": {"zh": "经典", "en": "Classic"},
    "compare_original": {"zh": "对比原图", "en": "Compare"},
    "original_label": {"zh": "原图", "en": "Original"},
    "pixel_label": {"zh": "填色图", "en": "Pixel art"},
    "reset_defaults": {"zh": "恢复默认", "en": "Defaults"},
    "fidelity": {"zh": "· 与原图相似 {score}%", "en": "· {score}% like the original"},
    "fidelity_adjusted": {"zh": "（含你的调整）", "en": " (incl. your edits)"},
    "creating_picture": {"zh": "正在生成填色图……", "en": "Creating your picture…"},
    "use_recommended": {"zh": "使用推荐", "en": "Use it"},
    "recommend_working": {"zh": "正在计算推荐的颜色数……", "en": "Finding a good color count…"},
    "recommended_colors": {"zh": "推荐 {count} 种颜色：能还原这张图，颜色之间也好区分",
                           "en": "Recommended: {count} colors (faithful and easy to tell apart)"},
    "similar_warning": {"zh": "· 其中 {pairs} 对颜色很接近", "en": "· {pairs} pairs of colors look alike"},
    "ai_assist": {"zh": "AI 识别", "en": "AI assist"},
    "crop_to_head": {"zh": "裁到头部", "en": "Crop to Head"},
    "blur_background": {"zh": "虚化背景", "en": "Blur background"},
    "ai_analyzing": {"zh": "AI 正在识别人脸和主体……", "en": "AI is looking for faces and the subject…"},
    "ai_failed": {"zh": "AI 识别没有成功，照常转换", "en": "AI analysis failed; converting normally"},
    "ai_found_faces_subject": {"zh": "AI：找到 {faces} 张人脸和主体，五官会保留更多细节",
                               "en": "AI: found {faces} face(s) and the subject; facial features keep more detail"},
    "ai_found_faces": {"zh": "AI：找到 {faces} 张人脸，五官会保留更多细节",
                       "en": "AI: found {faces} face(s); facial features keep more detail"},
    "ai_found_subject": {"zh": "AI：找到主体，可以虚化背景", "en": "AI: found the subject; you can blur the background"},
    "ai_classic_note": {"zh": "AI：找到 {faces} 张人脸（经典模式不加强五官细节，但可以裁到头部、虚化背景）",
                        "en": "AI: found {faces} face(s) (Classic mode doesn't sharpen faces, but cropping and blur still work)"},
    "ai_found_nothing": {"zh": "AI：没有找到人脸或明显的主体", "en": "AI: no face or clear subject found"},
    "name": {"zh": "名字", "en": "Name"},
    "start_coloring": {"zh": "开始填色", "en": "Start Coloring"},
    "preview_info": {"zh": "{width} × {height} 格 · {colors} 种颜色",
                     "en": "{width} × {height} cells · {colors} colors"},
    "load_failed": {"zh": "无法打开这张图片：{error}", "en": "Could not open this image: {error}"},
    "pick_photo_title": {"zh": "选择一张照片", "en": "Choose a photo"},

    # 设置页面
    "language": {"zh": "语言", "en": "Language"},
    "wrong_mode": {"zh": "颜色填错时", "en": "When the color is wrong"},
    "wrong_block": {"zh": "不让填", "en": "Don't paint"},
    "wrong_allow": {"zh": "填上但标为错误", "en": "Paint, mark as wrong"},
    "grid_limit": {"zh": "格子上限（长边）", "en": "Max grid size (long side)"},
    "color_limit": {"zh": "颜色上限", "en": "Max colors"},
    "sound": {"zh": "音效", "en": "Sound effects"},
    "music": {"zh": "背景音乐", "en": "Background music"},
    "sound_volume": {"zh": "音效音量", "en": "Sound volume"},
    "music_volume": {"zh": "音乐音量", "en": "Music volume"},
    "now_playing": {"zh": "正在播放：{track}", "en": "Now playing: {track}"},
    "nothing_playing": {"zh": "音乐准备中……", "en": "Preparing music…"},
    "music_is_off": {"zh": "背景音乐已关闭", "en": "Background music is off"},
    "no_my_music": {"zh": "\"我的音乐\"里还没有歌，先导入几首吧", "en": "No songs in My music yet. Import some first."},
    "next_track": {"zh": "下一首", "en": "Next"},
    "music_source": {"zh": "曲库", "en": "Play from"},
    "source_all": {"zh": "全部", "en": "All"},
    "source_featured": {"zh": "精选", "en": "Featured"},
    "source_synth": {"zh": "合成", "en": "Synth"},
    "source_mine": {"zh": "我的音乐", "en": "My music"},
    "my_music": {"zh": "我的音乐", "en": "My music"},
    "import_music": {"zh": "导入音乐", "en": "Import Music"},
    "my_music_count": {"zh": "已导入 {count} 首（支持 MP3、OGG、FLAC、WAV、M4A 等）",
                       "en": "{count} imported (MP3, OGG, FLAC, WAV, M4A …)"},
    "importing_music": {"zh": "正在导入……", "en": "Importing…"},
    "import_music_failed": {"zh": "这些文件没能导入：\n{files}", "en": "Could not import:\n{files}"},
    "confirm_delete_music": {"zh": "确定要删除「{name}」吗？", "en": "Delete \"{name}\"?"},
    "pick_music_title": {"zh": "选择音乐（可以多选）", "en": "Choose music (you can pick several)"},
    "music_music_box": {"zh": "音乐盒的早晨", "en": "Music Box Morning"},
    "music_rainy": {"zh": "雨天的窗边", "en": "Rainy Window"},
    "music_garden": {"zh": "花园散步", "en": "Garden Stroll"},
    "music_starry": {"zh": "星空", "en": "Starry Night"},
    "music_sunday": {"zh": "慵懒的周日", "en": "Lazy Sunday"},
    "on": {"zh": "开", "en": "On"},
    "off": {"zh": "关", "en": "Off"},
    "warning": {"zh": "注意", "en": "Warning"},
    "grid_warning": {
        "zh": "格子长边超过 128 时，图片会非常大（{value} × {value} 约 {cells_wan} 万格），"
              "填色、缩放和保存都可能卡顿。确定要开启吗？",
        "en": "Above 128 cells the picture gets very large ({value} × {value} ≈ {cells_k}k cells). "
              "Painting, zooming and saving may lag. Enable anyway?",
    },
    "color_warning": {
        "zh": "颜色超过 36 种时，相近的颜色会很难分辨，图也更难填完。确定要开启吗？",
        "en": "With more than 36 colors, similar colors become hard to tell apart. Enable anyway?",
    },

    # 网页版（手机）
    "web_language_zh": {"zh": "中文", "en": "中文"},
    "web_language_en": {"zh": "English", "en": "English"},
    "web_loading_converter": {"zh": "第一次导入照片：正在下载转换工具（约 17 MB，以后不用再下载）……",
                              "en": "First photo: downloading the converter (about 17 MB, only once)…"},
    "web_converting": {"zh": "正在转换……", "en": "Converting…"},
    "web_convert_failed": {"zh": "转换失败。请检查网络后再试一次，或者换一张照片。",
                           "en": "Conversion failed. Check your internet connection and try again, or pick another photo."},
    "web_anime_faces": {"zh": "动漫脸识别", "en": "Anime faces"},
    "web_ai_loading": {"zh": "第一次识别：正在下载动漫脸识别工具（约 26 MB，以后不用再下载）……",
                       "en": "First time: downloading anime face recognition (about 26 MB, only once)…"},
    "web_ai_looking": {"zh": "正在找动漫脸……", "en": "Looking for anime faces…"},
    "web_ai_found": {"zh": "找到 {faces} 张动漫脸，可以点图片上的\"裁到头部\"",
                     "en": "Found {faces} anime face(s). Tap \"Crop to Head\" on the picture"},
    "web_ai_none": {"zh": "没有找到动漫脸", "en": "No anime face found"},
    "web_ai_failed": {"zh": "识别没有成功，照常转换。请检查网络后重新选照片",
                      "en": "Recognition failed; converting normally. Check your connection and pick the photo again"},
    "web_hold_to_compare": {"zh": "按住看原图", "en": "Hold to compare"},
    "web_saved_to_downloads": {"zh": "已保存到\"下载\"文件夹", "en": "Saved to your Downloads folder"},
    "tool_picker": {"zh": "吸管", "en": "Picker"},
    "web_adjust": {"zh": "画面调整", "en": "Adjust the photo"},
    "web_crop": {"zh": "裁剪", "en": "Crop"},
    "web_crop_done": {"zh": "完成", "en": "Done"},
    "web_export_ready": {"zh": "做好了！", "en": "Ready!"},
    "web_save_file": {"zh": "保存", "en": "Save"},
    "web_online_credit": {"zh": "来自维基共享资源（Wikimedia Commons），只搜索公有领域或 CC0 的作品。",
                          "en": "From Wikimedia Commons; only public-domain or CC0 artworks are shown."},
    "web_online_free": {"zh": "可以自由使用", "en": "free to use"},
    "web_online_source": {"zh": "在维基共享资源上查看", "en": "View on Wikimedia Commons"},
    "web_online_error": {"zh": "连不上图片服务器，请检查网络后再试。",
                         "en": "Can't reach the image server. Check your internet connection and try again."},
    "web_search_online": {"zh": "在线搜索", "en": "Search online"},
    "web_my_music_count": {"zh": "已导入 {count} 首（MP3、M4A、WAV 等），只存在这台设备上",
                           "en": "{count} imported (MP3, M4A, WAV …), stored on this device only"},
    "web_nothing_here": {"zh": "这里没有 {number} 号格子。用两根手指放大，或者点上面的灯泡找一格",
                         "en": "No {number}s here. Zoom in with two fingers, or tap the light bulb to find one"},
    "web_already_complete": {"zh": "这幅画已经填完了。想再填一次，可以在\"我的作品\"里点\"…\"→\"重新开始\"",
                             "en": "This picture is finished. To color it again, tap \"…\" → \"Restart\" in My Works"},
    "web_save_failed": {"zh": "进度没有存上，正在自动重试。手机空间可能不够了，先别关掉这个 App",
                        "en": "Your progress isn't saved yet. Trying again automatically. "
                              "Your phone may be out of space; keep the app open"},
    "web_store_failed": {"zh": "没有存上，手机空间可能不够了", "en": "Couldn't save. Your phone may be out of space"},
    "web_leave_title": {"zh": "进度还没有存上", "en": "Progress not saved"},
    "web_leave_text": {"zh": "现在离开，最近填的格子会丢掉。可以先清理一下手机空间，再试一次。",
                       "en": "If you leave now, the cells you filled most recently will be lost. "
                             "You can free up some space and try again."},
    "web_save_again": {"zh": "再存一次", "en": "Try again"},
    "web_leave_anyway": {"zh": "不存，直接离开", "en": "Leave without saving"},
    "web_install_title": {"zh": "放到手机主屏幕", "en": "Add to your home screen"},
    "web_install_ios": {"zh": "iPhone / iPad：在 Safari 里点\"分享\"按钮，再点\"添加到主屏幕\"。以后从主屏幕打开，没有网络也能玩。",
                        "en": "iPhone / iPad: in Safari, tap the Share button, then \"Add to Home Screen\". "
                              "Open it from the home screen; it also works offline."},
    "web_install_android": {"zh": "Android：在 Chrome 里点右上角的菜单，再点\"安装应用\"或\"添加到主屏幕\"。",
                            "en": "Android: in Chrome, open the menu (top right) and tap \"Install app\" or \"Add to Home screen\"."},
    "web_install_button": {"zh": "安装到这台设备", "en": "Install on this device"},
}


def tr(key, language, **values):
    """取出 key 对应的文字；找不到翻译时退回中文，再找不到就显示 key 本身。"""
    entry = STRINGS.get(key)
    if entry is None:
        return key
    text = entry.get(language) or entry["zh"]
    return text.format_map(_Values(KEY_NAMES, **values))


class _Values(dict):
    """填占位符用的字典：没有给出的占位符原样保留，不会出错。"""

    def __missing__(self, key):
        return "{" + key + "}"


def project_name(meta, language):
    """
    作品显示的名字。内置图的作品如果还是默认名字（任何一种语言的），
    就按当前语言显示；玩家自己改过的名字原样显示。
    """
    source = meta.get("source", "")
    if source.startswith("library:"):
        key = "library_" + source.split(":", 1)[1]
        if key in STRINGS and meta["name"] in STRINGS[key].values():
            return tr(key, language)
    return meta["name"]
