"""生成 DesktopFoldBox 应用图标 — 极简文件夹收纳设计"""

import struct
from PIL import Image, ImageDraw

SIZES = [16, 32, 48, 64, 128, 256]
BLUE = "#4A90D9"
DARK = "#2C3E50"
WHITE = "#FFFFFF"
ACCENT = "#52B788"  # 清新绿点缀


def create_icon_png(size):
    """绘制单个尺寸的图标 — 简化版收纳盒+文件夹"""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    m = max(2, size // 14)
    s = size - 2 * m

    # --- 背景圆角框（"盒子"）---
    r = max(2, s // 4)
    draw.rounded_rectangle([m, m, m + s, m + s], radius=r, fill=BLUE)

    # --- 盒子内白色"文件夹"形状（梯形开口）---
    if size >= 32:
        pad = max(2, s // 6)
        f_x = m + pad
        f_y = m + pad + s // 8
        f_w = s - 2 * pad
        f_h = s - 2 * pad - s // 8

        # 文件夹主体 (白色圆角矩形)
        fr = max(1, f_w // 10)
        draw.rounded_rectangle(
            [f_x, f_y, f_x + f_w, f_y + f_h],
            radius=fr, fill=WHITE,
        )

        # 文件夹"前盖"——下半部分加深表示折层
        cover_h = f_h // 2
        draw.rounded_rectangle(
            [f_x, f_y + cover_h, f_x + f_w, f_y + f_h],
            radius=fr, fill="#E8ECF0",
        )

        # 文件夹标签（小矩形从文件夹顶部伸出）
        tab_w = max(3, f_w // 5)
        tab_h = max(3, f_h // 4)
        tab_x = f_x + f_w // 5
        tab_y = f_y - tab_h // 3
        draw.rounded_rectangle(
            [tab_x, tab_y, tab_x + tab_w, tab_y + tab_h],
            radius=1, fill=ACCENT,
        )

        # 第二个标签（略短）
        tab_x2 = tab_x + tab_w + f_w // 10
        draw.rounded_rectangle(
            [tab_x2, tab_y + 2, tab_x2 + tab_w * 3 // 4, tab_y + tab_h],
            radius=1, fill=DARK, width=0,
        )
        # 用纯色填充第二个标签（深色强调）
        draw.rounded_rectangle(
            [tab_x2, tab_y + 2, tab_x2 + tab_w * 3 // 4, tab_y + tab_h],
            radius=1, fill="#5D7B93",
        )

        # 文件夹上的横线（表示内部文件内容）
        if size >= 48:
            line_w = max(1, size // 48)
            for i in range(2):
                ly = f_y + f_h // 4 + i * (f_h // 4)
                draw.line(
                    [(f_x + f_w // 4, ly), (f_x + f_w * 3 // 4, ly)],
                    fill="#C0C8D0", width=line_w,
                )

    # --- 右下角小折角（"fold" 概念）---
    if size >= 48:
        fold = max(4, s // 5)
        fx = m + s - fold
        fy = m + s - fold
        # 白色三角 — 折角效果
        draw.polygon(
            [(fx, fy), (m + s, fy), (fx, m + s)],
            fill="#3A7BC8",
        )
        # 折角上的小三角高光
        draw.polygon(
            [(fx, fy), (m + s - 2, fy), (fx, m + s - 2)],
            fill=WHITE,
        )

    return img


def create_ico(output_path="icon.ico"):
    """生成多尺寸 .ico 文件 + PNG"""
    images = []
    for size in SIZES:
        img = create_icon_png(size)
        images.append(img)

    # ICO header
    header = struct.pack("<HHH", 0, 1, len(images))
    data_offsets = []
    image_data = []
    for i, img in enumerate(images):
        buf = __import__("io").BytesIO()
        img.save(buf, format="PNG")
        png_data = buf.getvalue()
        image_data.append(png_data)
        data_offsets.append(6 + 16 * len(images) if i == 0
                           else data_offsets[-1] + len(image_data[i - 1]))

    with open(output_path, "wb") as f:
        f.write(header)
        for i, img in enumerate(images):
            w = img.width if img.width < 256 else 0
            h = img.height if img.height < 256 else 0
            f.write(struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32,
                                len(image_data[i]), data_offsets[i]))
        for data in image_data:
            f.write(data)

    png_path = output_path.replace(".ico", ".png")
    create_icon_png(256).save(png_path, format="PNG")
    print(f"[OK] {output_path} ({len(SIZES)} sizes) + {png_path}")


if __name__ == "__main__":
    create_ico("icon.ico")
