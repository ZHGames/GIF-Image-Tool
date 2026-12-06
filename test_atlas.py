import tempfile
import unittest
from pathlib import Path
from PIL import Image
from atlas import decode, layout, compose


class AtlasTests(unittest.TestCase):
    def test_decode_disposal_and_timing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'sample.gif'
            a = Image.new('RGBA', (40, 30), (0, 0, 0, 0))
            b = a.copy()
            a.paste('red', (0, 0, 10, 10))
            b.paste('blue', (20, 10, 30, 20))
            a.save(path, save_all=True, append_images=[b], duration=[100, 300], disposal=2, loop=0)
            frames, timing = decode(path)
            self.assertEqual(timing, [100, 300])
            self.assertEqual(frames[1].getpixel((2, 2))[3], 0)
            plan = layout(frames, timing, columns=2, fps=10)
            self.assertEqual(plan[0], [0, 1, 1, 1])
            atlas = compose(frames, plan)
            self.assertEqual(atlas.size, (80, 60))
            self.assertEqual(atlas.getpixel((65, 15)), (0, 0, 255, 255))

    def test_limit_and_transparent_padding(self):
        frames = [Image.new('RGBA', (400, 200), 'red')] * 17
        plan = layout(frames, [100]*17, limit=512)
        atlas = compose(frames, plan)
        self.assertLessEqual(max(atlas.size), 512)
        self.assertEqual(atlas.getpixel((atlas.width-1, atlas.height-1))[3], 0)
        plan = layout(frames[:1], [100], width=100, height=100)
        atlas = compose(frames, plan)
        self.assertEqual(atlas.getpixel((50, 0))[3], 0)
        self.assertEqual(atlas.getpixel((50, 50))[3], 255)


if __name__ == '__main__':
    unittest.main()
