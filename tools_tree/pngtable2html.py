#!/usr/bin/env python3

import argparse
from html import escape
import os
from pathlib import Path
import sys
from urllib.parse import quote_from_bytes


MEDIA_SUFFIXES = ('.png', '.svg', '.pdf')
URL_PREFIXES = ('http://', 'https://', 'file://')
DEFAULT_COLUMNS = 1
DEFAULT_SINGLE_COLUMN_WIDTH = 1000
DEFAULT_MULTI_COLUMN_WIDTH = 600


class ColumnsOrComment(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, values)
        namespace.comment = values


parser = argparse.ArgumentParser(
    description='将图片列表或 TSV 文本清单转换为 HTML。省略输入时递归扫描当前目录的 PNG。',
)
parser.add_argument('inputs', nargs='*', metavar='文件',
                    help='一个 TSV 文本清单，或按显示顺序传入 PNG、SVG、PDF 文件')
parser.add_argument('-o', '--foname', type=str, default=None,
                    help='输出 HTML。图片模式默认 view.html，文本清单默认输出到终端')
parser.add_argument('-s', '--sep', type=str, default=None,
                    help=r"字段分隔符，例如 -s $'\t' 使用制表符分隔")
parser.add_argument('-w', '--width', type=str,
                    help=f'图片宽度（像素）。单列默认 {DEFAULT_SINGLE_COLUMN_WIDTH}，'
                         f'多列默认 {DEFAULT_MULTI_COLUMN_WIDTH}，文本清单按有效行的最大列数选择')
parser.add_argument('-c', dest='short_columns', action=ColumnsOrComment, metavar='值',
                    help='图片模式设置列数，文本清单模式设置注释前缀')
parser.add_argument('--comment', default='#', metavar='前缀',
                    help='文本清单的注释前缀，默认为 #')
parser.add_argument('-f', '--force', action='store_true',
                    help='是否强制所有行使用表格，不判断只有第一列的行。')
parser.add_argument('--hide-path', action='store_true',
                    help='隐藏 PNG、SVG、PDF 的路径文字')
parser.add_argument('--cols', type=int, metavar='列数',
                    help=f'图片模式每行的最大图片数，默认为 {DEFAULT_COLUMNS}')

# 将 -- 后的路径直接作为位置参数，保留以连字符开头的文件名。
options = sys.argv[1:]
literal_paths = []
if '--' in options:
    separator = options.index('--')
    options, literal_paths = options[:separator], options[separator + 1:]
parse_args = getattr(parser, 'parse_intermixed_args', parser.parse_args)
args = parse_args(options)
paths = args.inputs + literal_paths

if args.cols is not None and args.cols < 1:
    parser.error('--cols 必须是正整数')

table_input = len(paths) == 1 and not paths[0].lower().endswith(MEDIA_SUFFIXES)
if table_input:
    if args.cols is not None:
        parser.error('文本清单按原有行列排版，不能使用 --cols')
    finame = paths[0]
    foname = args.foname
    title = Path(finame).name
    force = args.force
    comment = args.comment
    try:
        with open(finame) as fi:
            Llines = [line.strip().split(args.sep) for line in fi]
    except (OSError, ValueError) as error:
        parser.error(f'无法读取文本清单 {finame}：{error}')
    cols = max(
        (len(row) for row in Llines if row and not (comment and row[0].startswith(comment))),
        default=DEFAULT_COLUMNS,
    )
else:
    cols = args.cols or DEFAULT_COLUMNS
    if args.short_columns is not None:
        try:
            short_columns = int(args.short_columns)
        except ValueError:
            parser.error('图片模式下 -c 必须是正整数')
        if short_columns < 1:
            parser.error('图片模式下 -c 必须是正整数')
        if args.cols is None:
            cols = short_columns

    if not paths:
        for directory, _, filenames in os.walk('.'):
            for filename in filenames:
                path = Path(directory) / filename
                if filename.lower().endswith('.png') and path.is_file():
                    paths.append(str(path))
        paths.sort()
        if not paths:
            parser.error('当前目录及子目录中没有找到 PNG 文件')
    else:
        for path in paths:
            if not path.lower().endswith(MEDIA_SUFFIXES):
                parser.error(f'请传入一个文本清单或一组 PNG、SVG、PDF 文件：{path}')
            if not path.startswith(URL_PREFIXES) and not Path(path).is_file():
                parser.error(f'图片文件不存在：{path}')

    foname = args.foname or 'view.html'
    title = Path.cwd().name
    output_dir = Path(foname).parent
    force = True
    comment = None
    Llines = [paths[index:index + cols] for index in range(0, len(paths), cols)]

default_width = DEFAULT_SINGLE_COLUMN_WIDTH if cols == 1 else DEFAULT_MULTI_COLUMN_WIDTH
width = args.width if args.width is not None else default_width

header = """<!DOCTYPE html>
<html>

<head>
    <title>table-%s</title>
    <meta charset="utf-8">
    <style>
        /* --- 基础表格样式 --- */
        p { margin: 0 0 10.5px; display: block; margin-block-start: 0.3em; margin-block-end: 1em; }
        table { border-collapse: collapse; min-width: 450px; font-size: 12px; border-spacing: 0; text-align: left; border-width: 1px; border-style: double; }
        td { padding: 5px 10px; font-family: 'Trebuchet MS', Arial, sans-serif; vertical-align: top; width: 450px; border-width: 1px; word-wrap: break-word; word-break: break-all; font-size: 14px; color: #434242; }
        
        /* 表格内图片样式 */
        table img, table object {
            box-sizing: border-box;
            max-height: 95vh;
            max-height: 95dvh;
        }
        table img {
            width: IMG_WIDTHpx;
            object-fit: contain;
            object-position: left top;
            cursor: zoom-in;
            transition: opacity 0.2s;
            border: 2px solid transparent;
        }
        table img:hover { opacity: 0.8; border-color: #aaa; }

        /* SVG和PDF对象样式 */
        object {
            width: IMG_WIDTHpx;
        }

        /* --- Lightbox (图片查看器) 样式 --- */
        #lightbox-overlay {
            display: none;
            position: fixed;
            z-index: 10000;
            left: 0; top: 0;
            width: 100%; height: 100%;
            background-color: rgba(0, 0, 0, 0.95);
            justify-content: center;
            align-items: center;
            flex-direction: column;
            user-select: none;
            overflow: hidden;
        }

        #img-wrapper {
            display: flex;
            justify-content: center;
            align-items: center;
            width: 100%; height: 100%;
            pointer-events: none;
        }

        #lightbox-image {
            max-width: 90%;
            max-height: 80vh;
            max-height: 80dvh;
            object-fit: contain;
            box-shadow: 0 0 20px rgba(255, 255, 255, 0.1);
            cursor: zoom-in;
            pointer-events: auto;
            transform-origin: center center;
            will-change: transform;
            transition: transform 0.1s linear;
            animation: zoomIn 0.3s;
        }

        /* 放大时的鼠标样式 */
        #lightbox-image.zoomed {
            cursor: grab;
        }

        @keyframes zoomIn { from {transform:scale(0.95); opacity:0} to {transform:scale(1); opacity:1} }

        /* 关闭按钮 */
        .lb-close {
            position: absolute; top: 20px; right: 35px;
            color: #f1f1f1; font-size: 40px; font-weight: bold;
            cursor: pointer; z-index: 10005;
        }

        /* 导航按钮 */
        .lb-btn {
            cursor: pointer; position: absolute; top: 50%;
            padding: 16px; margin-top: -50px;
            color: white; font-weight: bold; font-size: 30px;
            transition: 0.3s; border-radius: 3px;
            background-color: rgba(255, 255, 255, 0.1);
            z-index: 10005;
        }
        .lb-btn:hover { background-color: rgba(255, 255, 255, 0.3); }
        .lb-prev { left: 20px; }
        .lb-next { right: 20px; }

        /* 顶部位置导航栏 */
        #lb-counter {
            position: absolute; top: 20px; left: 35px;
            color: #fff; font-size: 16px; font-family: monospace;
            background: rgba(255, 255, 255, 0.2);
            padding: 5px 10px; border-radius: 4px;
            z-index: 10005;
        }

        /* 底部描述文字 */
        #lb-caption {
            position: absolute; bottom: 20px;
            color: #ccc; font-size: 16px;
            text-align: center; max-width: 80%;
            z-index: 10005;
            background-color: rgba(0,0,0,0.5);
            padding: 5px 10px;
            border-radius: 5px;
        }
        #lb-caption:empty { display: none; }
    </style>
</head>
"""

# 使用字符串替换而不是格式化，避免%字符的冲突
header = header.replace('IMG_WIDTH', str(width))
header = header.replace('<title>table-%s</title>', '<title>table-%s</title>' % escape(title))

L_result = []
if foname:
    L_result.append(header)
    L_result.append("<body>\n")
    # 添加图片查看器的HTML结构
    L_result.append('''
<div id="lightbox-overlay">
    <div id="lb-counter"></div>
    <span class="lb-close" onclick="closeLightbox()">&times;</span>
    <a class="lb-btn lb-prev" onclick="move('left')">&#10094;</a>
    <a class="lb-btn lb-next" onclick="move('right')">&#10095;</a>
    <div id="img-wrapper">
        <img id="lightbox-image" src=""
             onclick="toggleZoom(event)"
             onmousemove="panImage(event)"
             onwheel="zoomWheel(event)">
    </div>
    <div id="lb-caption"></div>
</div>
''')
table_in = 0
for Lline in Llines:
    if len(Lline) == 1 and not force:
        if table_in == 1:
            L_result.append("</table>\n")
        L_result.append("<p>%s</p>\n" % Lline[0])
        table_in = 0
    else:
        if table_in == 0:
            L_result.append("<table>\n")
        L_result.append("<tr>")
        if not Lline:
            L_result.append('  <td><p> </p></td>')
        elif comment and Lline[0].startswith(comment):
            L_result.append(
                '  <td><p>%s</p></td>' % (' '.join(Lline).replace(comment, "", 1)))
        else:
            for x in Lline:
                label = x if table_input else escape(x)
                path_label = '' if args.hide_path else '<p>%s</p>' % label
                reference = x
                if not table_input:
                    if not x.startswith(URL_PREFIXES):
                        reference = quote_from_bytes(os.fsencode(os.path.relpath(x, output_dir)), safe='/')
                    reference = escape(reference, quote=True)
                suffix = x.lower() if not table_input else x
                if suffix.endswith(".png"):
                    L_result.append('  <td>%s<img src="%s" /></td>' % (path_label, reference))
                elif suffix.endswith(".svg"):
                    L_result.append(
                        '  <td>%s<object data="%s" type="image/svg+xml"></object></td>' % (path_label, reference))
                elif suffix.endswith(".pdf"):
                    pdf_style = 'height:680px;' if foname else f'width:{width}px;  height:680px;'
                    L_result.append(
                        '  <td>%s<object data="%s" type="application/pdf" style="%s" ></object></td>' % (path_label, reference, escape(pdf_style)))
                else:
                    L_result.append('  <td><p>%s</p></td>' % label)
        L_result.append("</tr>\n")
        table_in = 1
if table_in:
    L_result.append("</table>\n")
if foname:
    L_result.append('''
<script>
    document.addEventListener("DOMContentLoaded", function() {
        console.log("Lightbox script initialized.");

        // ================= 配置区域 =================
        const CLICK_ZOOM_LEVEL = 2.5; // 点击时放大的倍数
        const MAX_ZOOM = 5.0;         // 滚轮最大放大倍数
        const MIN_ZOOM = 1.0;         // 滚轮最小缩小倍数
        const ZOOM_STEP = 0.2;        // 滚轮滚动一次缩放的幅度
        // ===========================================

        const overlay = document.getElementById('lightbox-overlay');
        const lightboxImg = document.getElementById('lightbox-image');
        const captionText = document.getElementById('lb-caption');
        const counterText = document.getElementById('lb-counter');

        // 存储图片的二维矩阵
        const grid = [];
        let currentR = -1;
        let currentC = -1;
        
        // 状态变量
        let currentScale = 1.0;

        // 使用 Array.from 确保兼容性
        const rows = Array.from(document.querySelectorAll('table tr'));
        
        rows.forEach((tr, rIndex) => {
            const rowImgs = [];
            const cells = Array.from(tr.querySelectorAll('td'));

            cells.forEach((td, cIndex) => {
                const img = td.querySelector('img');
                if(img) {
                    // 绑定点击事件，使用闭包保存坐标
                    img.addEventListener('click', function(e) {
                        // 阻止事件冒泡，防止意外关闭或其他干扰
                        e.stopPropagation();
                        openLightbox(rIndex, cIndex);
                    });
                    rowImgs[cIndex] = img;
                } else {
                    rowImgs[cIndex] = null;
                }
            });
            grid.push(rowImgs);
        });

        console.log("Grid built with rows:", grid.length);

        // --- 核心逻辑 ---

        window.openLightbox = function(r, c) {
            currentR = r;
            currentC = c;
            updateView();
            overlay.style.display = "flex";
        };

        window.closeLightbox = function() {
            resetZoom();
            overlay.style.display = "none";
        };

        // 展平的阅读序列（行优先：从第一行第一列到最后一行最后一列）
        const flatList = [];
        grid.forEach(function(rowImgs, r) {
            rowImgs.forEach(function(im, c) {
                if (im) flatList.push({r: r, c: c});
            });
        });

        function flatIndexOf(r, c) {
            for (let i = 0; i < flatList.length; i++) {
                if (flatList[i].r === r && flatList[i].c === c) return i;
            }
            return -1;
        }

        window.move = function(direction) {
            resetZoom(); // 切换图片重置缩放

            if (direction === 'left' || direction === 'right') {
                // 阅读流导航：行末按右 → 下一行第一列；行首按左 → 上一行最后一列
                let idx = flatIndexOf(currentR, currentC);
                if (idx < 0) return;
                idx += (direction === 'right') ? 1 : -1;
                if (idx >= 0 && idx < flatList.length) {
                    currentR = flatList[idx].r;
                    currentC = flatList[idx].c;
                    updateView();
                }
            } else {
                // 上下导航：沿同列找最近的有图片的行
                const step = (direction === 'up') ? -1 : 1;
                let nextR = currentR + step;
                while (nextR >= 0 && nextR < grid.length) {
                    if (grid[nextR][currentC]) {
                        currentR = nextR;
                        updateView();
                        return;
                    }
                    nextR += step;
                }
            }
        };

        function updateView() {
            if (!grid[currentR] || !grid[currentR][currentC]) return;
            
            const imgObj = grid[currentR][currentC];
            lightboxImg.src = imgObj.src;
            counterText.innerText = `Row ${currentR + 1} / Col ${currentC + 1}`;

            // 尝试获取描述文字
            const prevP = imgObj.previousElementSibling;
            if(prevP && prevP.tagName === 'P') {
                captionText.innerText = prevP.innerText;
            } else {
                captionText.innerText = "";
            }
        }

        // --- 缩放逻辑 (点击 + 滚轮) ---

        function applyTransform() {
            lightboxImg.style.transform = `scale(${currentScale})`;
            
            if (currentScale > 1.05) {
                lightboxImg.classList.add('zoomed');
            } else {
                lightboxImg.classList.remove('zoomed');
                // 如果回到原大小，重置偏移中心
                lightboxImg.style.transformOrigin = "center center";
            }
        }

        // 1. 点击切换：在 1.0 和 CLICK_ZOOM_LEVEL 之间切换
        window.toggleZoom = function(e) {
            e.stopPropagation();
            
            // 如果当前已经放大了，点击则还原
            if (currentScale > 1.1) {
                currentScale = 1.0;
                lightboxImg.style.transformOrigin = "center center"; // 还原中心
            } else {
                // 如果是原图，则放大到预设值
                currentScale = CLICK_ZOOM_LEVEL;
                updateOrigin(e); // 以鼠标点击处为中心
            }
            applyTransform();
        };

        // 2. 滚轮缩放
        window.zoomWheel = function(e) {
            e.preventDefault(); // 阻止页面滚动

            // 计算新的缩放值
            const direction = e.deltaY > 0 ? -1 : 1;
            const newScale = currentScale + (direction * ZOOM_STEP);

            // 限制范围
            currentScale = Math.min(Math.max(newScale, MIN_ZOOM), MAX_ZOOM);

            // 如果在放大过程中，同时也更新中心点跟随鼠标
            if (currentScale > 1.0) {
                updateOrigin(e);
            }

            applyTransform();
        };

        // 3. 鼠标移动漫游 (仅在放大时生效)
        window.panImage = function(e) {
            if (currentScale > 1.1) {
                updateOrigin(e);
            }
        };

        // 计算鼠标在图片内的相对百分比位置
        function updateOrigin(e) {
            const rect = lightboxImg.getBoundingClientRect();
            let x = e.clientX - rect.left;
            let y = e.clientY - rect.top;
            
            // 转换为百分比 (0-100%)
            let xPercent = (x / rect.width) * 100;
            let yPercent = (y / rect.height) * 100;

            // 边界保护
            xPercent = Math.min(100, Math.max(0, xPercent));
            yPercent = Math.min(100, Math.max(0, yPercent));

            lightboxImg.style.transformOrigin = `${xPercent}% ${yPercent}%`;
        }

        function resetZoom() {
            currentScale = 1.0;
            lightboxImg.style.transformOrigin = "center center";
            applyTransform();
        }

        // --- 键盘事件 ---
        document.addEventListener('keydown', function(event) {
            if (overlay.style.display === "flex") {
                switch(event.key) {
                    case "Escape": closeLightbox(); break;
                    case "ArrowUp":    move('up'); event.preventDefault(); break;
                    case "ArrowDown":  move('down'); event.preventDefault(); break;
                    case "ArrowLeft":  move('left'); break;
                    case "ArrowRight": move('right'); break;
                }
            }
        });

        // --- 点击遮罩关闭 ---
        overlay.addEventListener('click', function(e) {
            // 只有点击黑色背景或img-wrapper才关闭
            if (e.target === overlay || e.target.id === 'img-wrapper') {
                closeLightbox();
            }
        });
    });
</script>
''')
    L_result.append("</body>")

if foname:
    try:
        with open(foname, 'w') as output:
            output.writelines(L_result)
    except OSError as error:
        parser.error(f'无法写入 HTML {foname}：{error}')
else:
    sys.stdout.writelines(L_result)
