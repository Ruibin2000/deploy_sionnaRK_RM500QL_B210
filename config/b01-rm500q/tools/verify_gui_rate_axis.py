#!/usr/bin/env python3
"""Render the installed GUI before/after real E2 traffic; no RF or ZMQ access."""
from collections import defaultdict
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import polyscope as ps
import polyscope.imgui as im
import polyscope.implot as plot
from sionna_rt_gui.config import load_config
from sionna_rt_gui.srk_demo import SrkDemo
from sionna_rt_gui.srk_channel_client import ChannelEmulatorClient
from sionna_rt_gui.srk_stats_client import UEStatsSubscriber,STATS_FIELDS_NAMES

import gui_stats

ROOT=Path(__file__).resolve().parents[1]


def main():
    output=ROOT/'results/gui-rate-axis';output.mkdir(mode=0o700,exist_ok=True)
    preferences=ROOT/'logs/gui-rate-axis-render';preferences.mkdir(mode=0o700,exist_ok=True)
    os.chdir(preferences)
    cfg=load_config(str(ROOT/'gui.yaml'));cfg.srk_demo.osm_credit_string=None
    gui_stats.configure()
    widget=object.__new__(SrkDemo)
    widget.cfg=cfg.srk_demo
    widget.main=SimpleNamespace(cfg=cfg,ui_scale=1,paths_taps=None,
        animation_config=SimpleNamespace(playing=False),
        scene=SimpleNamespace(_transmitters={'gNB':None},_receivers={'UE':None}))
    # Construct disconnected clients; no connect/send methods are invoked.
    widget.channel_client=ChannelEmulatorClient(cfg.srk_demo,cfg.paths)
    widget.stats_client=UEStatsSubscriber()
    widget.batch_cir_exporter=None;widget.stats_baselines=None
    widget.stats_baselines_reference_timestamp=None
    widget.stats_history=defaultdict(lambda:pd.DataFrame(columns=['ue_id','is_fake']+list(STATS_FIELDS_NAMES)))
    widget.plots_windows_flags=im.ImGuiWindowFlags_NoTitleBar|im.ImGuiWindowFlags_NoDecoration
    widget.plots_axes_flags=plot.ImPlotAxisFlags_NoSideSwitch|plot.ImPlotAxisFlags_NoHighlight
    reports=[json.loads(x) for x in (ROOT/'validation/e2-stats/gui-samples.jsonl').read_text().splitlines()]
    assert all(x['is_fake'] is False for x in reports)
    for report in reports[:3]:gui_stats.consume(widget,report,widget.process_ue_stats)
    ps.init('openGL3_egl');ps.set_build_default_gui_panels(False);ps.set_window_size(1054,1000)
    original_axis,original_end=plot.SetupAxis,plot.EndPlot
    state={'y_label':None,'phase':'idle'};rectangles=[]
    def axis(axis,label='',flags=0):
        result=original_axis(axis,label,flags)
        if axis==plot.ImAxis_Y1:state['y_label']=label
        if axis==plot.ImAxis_X1 and state['y_label']==STATS_FIELDS_NAMES['goodput'] and state['phase']=='zoom':
            plot.SetupAxisLimits(plot.ImAxis_X1,-10,0,cond=plot.ImPlotCond_Always)
        return result
    def end():
        if state['y_label']==STATS_FIELDS_NAMES['goodput']:
            rectangles.append(tuple(plot.GetPlotLimits()))
        return original_end()
    plot.SetupAxis,plot.EndPlot=axis,end
    try:
        ps.set_user_callback(lambda:gui_stats.draw(widget,widget.gui))
        for _ in range(3):ps.frame_tick()
        initial=rectangles[-1];assert initial[2:]==(0,100),initial
        ps.screenshot(str(output/'idle.png'),transparent_bg=False,include_UI=True)
        state['phase']='zoom';ps.frame_tick()
        assert rectangles[-1][:2]==(-10,0),rectangles[-1]
        state['phase']='traffic'
        for report in reports[3:]:gui_stats.consume(widget,report,widget.process_ue_stats)
        for _ in range(3):ps.frame_tick()
        final=rectangles[-1]
        peak=max(row.get('goodput_down',0) for report in reports for row in report['UE_stats'])
        assert peak>100 and final[2]==0 and final[3]>peak,(final,peak)
        assert final[:2]==(-10,0),final
        ps.screenshot(str(output/'traffic.png'),transparent_bg=False,include_UI=True)
        result={'passed':True,'actual_installed_GUI_renderer':True,'actual_E2_samples':len(reports),
                'initial_DRB_y_limits_mbps':initial[2:],'peak_real_DRB_mbps':peak,
                'expanded_DRB_y_limits_mbps':final[2:],'horizontal_zoom_preserved':final[:2],
                'radio_started_or_restarted':False,'backend':'software EGL'}
        (output/'render-check.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result,indent=2))
    finally:
        plot.SetupAxis,plot.EndPlot=original_axis,original_end
        widget.channel_client.disconnect();widget.stats_client.disconnect()


if __name__=='__main__':main()
