import json
import math
import os
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk, ImageOps


def decode(path):
    frames, durations = [], []
    with Image.open(path) as gif:
        for i in range(getattr(gif, 'n_frames', 1)):
            gif.seek(i)
            frames.append(gif.convert('RGBA').copy())
            durations.append(max(10, int(gif.info.get('duration', 100))))
    return frames, durations


def layout(frames, durations, columns=0, width=0, height=0, limit=4096, fps=0):
    indices = list(range(len(frames)))
    timing = list(durations)
    if fps:
        total = sum(durations)
        count = max(1, round(total * fps / 1000))
        indices, cursor, boundary = [], 0, durations[0]
        for n in range(count):
            time = n * total / count
            while cursor < len(frames) - 1 and time >= boundary:
                cursor += 1
                boundary += durations[cursor]
            indices.append(cursor)
        timing = [total / count] * count
    sw, sh = frames[0].size
    width = width or sw
    height = height or sh
    count = len(indices)
    if columns:
        columns = min(columns, count)
    else:
        # Choose an arrangement that preserves the most detail within the limit.
        columns = min(range(1, count + 1), key=lambda c: (
            -min(1, limit / (c * width), limit / (math.ceil(count / c) * height)),
            abs(math.log((c * width) / (math.ceil(count / c) * height))),
            c * math.ceil(count / c)))
    rows = math.ceil(count / columns)
    scale = min(1, limit / (columns * width), limit / (rows * height))
    w, h = int(width * scale), int(height * scale)
    if w < 1 or h < 1:
        raise ValueError('帧数过多或列数不合适，请提高尺寸上限或降低 FPS。')
    return indices, timing, columns, rows, w, h, scale


def compose(frames, plan):
    indices, timing, columns, rows, w, h, scale = plan
    atlas = Image.new('RGBA', (columns * w, rows * h))
    cache = {}
    for n, index in enumerate(indices):
        if index not in cache:
            cache[index] = ImageOps.pad(frames[index], (w, h), method=Image.Resampling.LANCZOS, color=(0, 0, 0, 0))
        atlas.paste(cache[index], ((n % columns) * w, (n // columns) * h))
    return atlas


class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title('GIF → UE 序列帧图集')
        self.root.geometry('1100x780')
        self.frames = []
        self.durations = []
        self.path = None
        self.timer = None
        self.index = 0
        self.plan = None
        self.atlas = None
        self.vars = {}
        bar = ttk.Frame(self.root, padding=12)
        bar.pack(fill='x')
        ttk.Button(bar, text='打开 GIF…', command=self.open).pack(side='left')
        ttk.Button(bar, text='导出 PNG + JSON…', command=self.export).pack(side='right')
        self.source = ttk.Label(self.root, text='请选择 GIF 文件。透明区域以棋盘格预览，导出时保留透明。', padding=10)
        self.source.pack(fill='x')
        settings = ttk.Frame(self.root, padding=10)
        settings.pack(fill='x')
        for label, key, default, options in [
            ('列数（0=自动）', 'columns', '0', None),
            ('单格宽（0=原宽）', 'width', '0', None),
            ('单格高（0=原高）', 'height', '0', None),
            ('最大边长', 'limit', '4096', ['2048', '4096', '8192']),
            ('FPS（0=原帧）', 'fps', '0', None),
        ]:
            group = ttk.Frame(settings)
            group.pack(side='left', padx=8)
            ttk.Label(group, text=label).pack(anchor='w')
            var = tk.StringVar(value=default)
            self.vars[key] = var
            widget = ttk.Combobox(group, textvariable=var, values=options, width=12, state='readonly') if options else ttk.Entry(group, textvariable=var, width=14)
            widget.pack()
        ttk.Button(settings, text='更新预览', command=self.refresh).pack(side='left', padx=10, pady=15)
        self.info = ttk.Label(self.root, text='', padding=10)
        self.info.pack(fill='x')
        panes = ttk.Panedwindow(self.root, orient='horizontal')
        panes.pack(fill='both', expand=True, padx=12, pady=5)
        left, right = ttk.LabelFrame(panes, text='图集预览'), ttk.LabelFrame(panes, text='动画预览')
        panes.add(left, weight=3)
        panes.add(right, weight=1)
        self.sheet_view = ttk.Label(left, anchor='center')
        self.sheet_view.pack(fill='both', expand=True)
        self.anim_view = ttk.Label(right, anchor='center')
        self.anim_view.pack(fill='both', expand=True)
        ttk.Label(self.root, text='尺寸超限时自动等比例缩小；修改宽高时以透明留边保持比例。排列顺序：从左到右、从上到下。\nUE：Rows / Columns 使用导出的行列数；末行空格不属于动画，请按有效帧数播放。', padding=12).pack(fill='x')

    def open(self):
        path = filedialog.askopenfilename(filetypes=[('GIF 动画', '*.gif')])
        if not path:
            return
        try:
            frames, durations = decode(path)
            self.frames, self.durations, self.path = frames, durations, Path(path)
            self.source.config(text=f'{self.path.name}  |  原始单帧 {frames[0].width} × {frames[0].height}  |  {len(frames)} 帧  |  {sum(durations) / 1000:.2f} 秒')
            self.refresh()
        except Exception as e:
            messagebox.showerror('打开失败', str(e))

    @staticmethod
    def preview(image, size):
        image = image.copy()
        image.thumbnail(size, Image.Resampling.LANCZOS)
        bg = Image.new('RGBA', image.size, '#c5c5c5')
        from PIL import ImageDraw
        draw = ImageDraw.Draw(bg)
        for y in range(0, bg.height, 12):
            for x in range(0, bg.width, 12):
                if (x // 12 + y // 12) % 2:
                    draw.rectangle((x, y, x + 11, y + 11), fill='#999999')
        bg.alpha_composite(image)
        return ImageTk.PhotoImage(bg)

    def refresh(self):
        if not self.frames:
            return
        try:
            values = {key: int(var.get()) for key, var in self.vars.items()}
            if any(v < 0 for v in values.values()) or values['limit'] not in (2048, 4096, 8192) or values['fps'] > 240:
                raise ValueError('请输入非负整数，FPS 范围为 0–240。')
            plan = layout(self.frames, self.durations, **values)
            if len(plan[0]) > 10000:
                raise ValueError('输出超过 10000 帧，请降低 FPS。')
            atlas = compose(self.frames, plan)
            self.plan, self.atlas = plan, atlas
            indices, timing, c, r, w, h, scale = plan
            self.info.config(text=f'{c} 列 × {r} 行  |  有效帧 {len(indices)}  |  单格 {w} × {h}  |  图集 {atlas.width} × {atlas.height}  |  播放约 {1000 / (sum(timing) / len(timing)):.2f} FPS' + ('  |  已按尺寸上限缩小' if scale < 1 else '') + ('  |  原始帧时长不一致，UE 匀速播放建议设置 FPS' if values['fps'] == 0 and len(set(self.durations)) > 1 else ''))
            self.sheet_photo = self.preview(atlas, (720, 520))
            self.sheet_view.config(image=self.sheet_photo)
            if self.timer:
                self.root.after_cancel(self.timer)
            self.index = 0
            self.tick()
        except Exception as e:
            messagebox.showerror('生成失败', str(e))

    def tick(self):
        indices, timing, c, r, w, h, scale = self.plan
        frame = ImageOps.pad(self.frames[indices[self.index]], (w, h), color=(0, 0, 0, 0))
        self.anim_photo = self.preview(frame, (280, 500))
        self.anim_view.config(image=self.anim_photo)
        duration = timing[self.index]
        self.index = (self.index + 1) % len(indices)
        self.timer = self.root.after(max(1, round(duration)), self.tick)

    def export(self):
        if not self.frames:
            messagebox.showinfo('提示', '请先打开 GIF。')
            return
        # Rebuild so export always reflects the current settings.
        self.atlas = None
        self.refresh()
        if self.atlas is None:
            return
        path = filedialog.asksaveasfilename(defaultextension='.png', initialfile=self.path.stem + '_atlas.png', filetypes=[('PNG 图集', '*.png')])
        if not path:
            return
        try:
            indices, timing, c, r, w, h, scale = self.plan
            target = Path(path)
            self.atlas.save(target)
            metadata = dict(source=self.path.name, columns=c, rows=r, frame_count=len(indices), cell_width=w, cell_height=h, atlas_width=self.atlas.width, atlas_height=self.atlas.height, duration_ms=sum(timing), average_fps=1000 * len(timing) / sum(timing), frame_durations_ms=timing, source_frame_indices=indices, order='row-major', empty_cells=c*r-len(indices), uniform_timing=len(set(timing)) == 1)
            target.with_suffix('.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
            messagebox.showinfo('导出成功', f'已保存：\n{target}\n{target.with_suffix(".json")}')
        except Exception as e:
            messagebox.showerror('导出失败', str(e))


if __name__ == '__main__':
    App().root.mainloop()
