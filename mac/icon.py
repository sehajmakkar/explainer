"""Draws the app icon."""
import sys
sys.path.insert(0, sys.argv[1])
from look import *


class Icon(Scene):
    def construct(self):
        tile = RoundedRectangle(corner_radius=1.45, width=6.6, height=6.6, fill_color="#0B0D10", fill_opacity=1, stroke_color="#33373D", stroke_width=6)
        play = Triangle().rotate(-PI / 2).scale_to_fit_height(3.3).round_corners(0.22).set_stroke(BLUE_, 34).set_fill(BLUE_, 0.16)
        play.move_to(RIGHT * 0.22)
        spark = play.copy().set_fill(opacity=0).set_stroke(YELLOW_, 34).pointwise_become_partial(play, 0.36, 0.62)
        self.add(tile, play, spark)


with tempconfig({"pixel_width": 1024, "pixel_height": 1024, "frame_width": 8, "frame_height": 8, "save_last_frame": True, "media_dir": sys.argv[2],
                 "format": "png", "transparent": True, "background_opacity": 0, "verbosity": "ERROR"}):
    s = Icon()
    s.render()
    print(s.renderer.file_writer.image_file_path)
