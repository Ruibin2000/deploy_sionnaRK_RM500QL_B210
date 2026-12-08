#!/usr/bin/env python3
"""Standard installed RK GUI with the actual scene carrier fixed to B01."""
import logging
import argparse
import json
import os
import time
from pathlib import Path

import polyscope as ps
from sionna_rt_gui.config import load_config
from sionna_rt_gui.gui import SionnaRtGui
import gui_stats
import mps_runtime

ROOT = Path(__file__).resolve().parents[1]
gui_stats.configure()


class B01Gui(SionnaRtGui):
    def __init__(self, cfg,noise_enabled=False):
        super().__init__(cfg)
        ps.set_max_fps(20)
        # The stock demo clears paths after creating its example scene. With
        # throttling enabled, its immediate rebuild can be skipped forever
        # while animation is paused. Compute the initial CIR once, without
        # sending it or enabling playback.
        if self.paths_taps is None:
            self.update_paths(show=True,force=True)
        membership=mps_runtime.require_client(os.getpid())
        (ROOT/'results/gui-mps-membership.json').write_text(json.dumps({'pid':os.getpid(),'clients':membership,
            'cpu_affinity':sorted(os.sched_getaffinity(0)),'pipe':str(mps_runtime.PIPE),'MPS_ACTIVE_THREAD_PERCENTAGE':20,
            'max_fps':20,'rendering_mode':cfg.rendering.mode.name,'samples_per_src':cfg.paths.samples_per_src,
            'GUI_noise_enabled':noise_enabled},indent=2)+'\n')
        if self.srk_demo:
            self.srk_demo.b01_noise_enabled=noise_enabled
            original = self.srk_demo.process_ue_stats
            def consume(payload):
                gui_stats.consume(self.srk_demo,payload,original)
            self.srk_demo.process_ue_stats = consume
            original_gui = self.srk_demo.gui
            def draw():
                gui_stats.draw(self.srk_demo, original_gui)
            self.srk_demo.gui = draw

    def tick(self):
        if self.srk_demo:
            gui_stats.expire(self.srk_demo)
        super().tick()

    def load_scene(self, scene_path, recenter_camera=True):
        super().load_scene(scene_path, recenter_camera=recenter_camera)
        # This installed GUI's PathsConfig has no frequency YAML field. Its
        # handshake writes a dynamic paths.frequency attribute which the RT
        # scene does not read. Set the supported Scene.frequency property.
        self.scene.frequency = 3600000000
        logging.getLogger(__name__).info('B01 RT scene frequency fixed at 3600000000 Hz')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-noise',action='store_true')
    parser.add_argument('--send-cir',action='store_true')
    parser.add_argument('--validate-seconds',type=int,default=0,help=argparse.SUPPRESS)
    parser.add_argument('--validate-send-cir',action='store_true',help=argparse.SUPPRESS)
    args=parser.parse_args()
    cfg = load_config(str(ROOT/'gui.yaml'))
    logging.basicConfig(level=cfg.log_level, format='%(asctime)s %(levelname)s %(message)s')
    app = B01Gui(cfg,noise_enabled=args.with_noise)
    started=time.monotonic()
    enabled=False
    def tick():
        nonlocal enabled
        app.tick()
        elapsed=time.monotonic()-started
        send_delay=10 if args.validate_send_cir else 1
        if (args.send_cir or args.validate_send_cir) and not enabled and elapsed>send_delay:
            if app.paths_taps is None:raise ValueError('GUI validation has no computed CIR')
            app.cfg.srk_demo.cir_send_updates=True
            app.set_all_animations_playing(True)
            enabled=True
            logging.info('B01: actual GUI CIR updates enabled')
        if args.validate_seconds and elapsed>=args.validate_seconds:
            ps.unshow()
    ps.set_user_callback(tick)
    logging.info('B01 GUI ready; MPS verified, capped20FPS, added noise: %s',
                 'GUI settings' if args.with_noise else 'zero')
    ps.show()


if __name__ == '__main__':
    main()
