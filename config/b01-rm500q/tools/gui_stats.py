"""Process-local GUI adaptation for measured106PRB stats and fresh data only."""
import math
import time
from sionna_rt_gui.srk_stats_client import STATS_FIELDS_NAMES, STATS_FIELDS_RANGES, STATS_FIELDS_TYPES


def configure():
    STATS_FIELDS_RANGES.update(num_prbs_down=(0,106),num_prbs_up=(0,106),goodput_down=(0,100),goodput_up=(0,100))
    STATS_FIELDS_NAMES.update(goodput='DRB rate (Mbit/s)',goodput_down='DRB rate DL (Mbit/s)',goodput_up='DRB rate UL (Mbit/s)')
    STATS_FIELDS_NAMES['bler']='BLER (MAC EWMA)'
    # The standard plotter expects directional pairs. Unknown counterparts
    # remain NaN in its DataFrame; no DL PUSCH SNR is invented.
    for field, label, bounds in [('pusch_snr', 'UL SNR (dB)', (-64, 64))]:
        STATS_FIELDS_NAMES[field] = label
        for direction in ['down', 'up']:
            key = field+'_'+direction
            STATS_FIELDS_NAMES[key] = label
            STATS_FIELDS_TYPES[key] = float
            STATS_FIELDS_RANGES[key] = bounds


def consume(demo,payload,original):
    demo.b01_stats_received_at = time.monotonic()
    demo.b01_stats_status = payload.get('stats_status', 'live')
    if payload.get('stats_status') in ['waiting','stale','no_ue']:
        demo.stats_history.clear()
        return
    active={row['ue_id'] for row in payload.get('UE_stats',[])}
    for ue_id in list(demo.stats_history):
        if ue_id not in active:del demo.stats_history[ue_id]
    for row in payload.get('UE_stats',[]):
        for key in ['goodput_down','goodput_up']:
            value=row.get(key)
            if isinstance(value,(int,float)) and math.isfinite(value) and value>=0:
                upper=math.ceil(value*1.15/10)*10
                STATS_FIELDS_RANGES[key]=(0,max(STATS_FIELDS_RANGES[key][1],upper))
    original(payload)


def expire(demo, now=None):
    """Clear the plot even if the publisher exits without a final packet."""
    received = getattr(demo, 'b01_stats_received_at', None)
    now = time.monotonic() if now is None else now
    if received is not None and now-received > 1.5:
        demo.stats_history.clear()
        demo.b01_stats_received_at = None
        demo.b01_stats_status = 'timeout'
        return True
    return False


def compact_size(viewport, scale, fields):
    """Fit CIR and the statistics into one continuous right-hand column."""
    scale = max(.1, scale)
    logical_width,logical_height=viewport[0]/scale,viewport[1]/scale
    width = max(100,min(600,max(340,logical_width*.46),logical_width-20))
    # The original renderer anchors CIR at the top and stats at the bottom.
    # Reserving one extra row for CIR leaves exactly10px between the windows.
    height = max(30,(logical_height-30)/(max(1,fields)+1))
    return width, height


def draw(demo, original):
    """Use smaller fonts without shrinking the chart dimensions."""
    import polyscope.imgui as psim
    style=psim.GetStyle()
    original_scale=style.FontScaleMain
    style.FontScaleMain=original_scale*.8
    try:
        _draw(demo,original)
    finally:
        style.FontScaleMain=original_scale


def _draw_original_with_rate_axis(demo,original):
    """Refresh only DRB Y limits; the installed plotter uses Once by default."""
    import polyscope.implot as plot
    setup_axis,setup_limits=plot.SetupAxis,plot.SetupAxesLimits
    y_label=None
    def axis(axis,label='',flags=0):
        nonlocal y_label
        if axis==plot.ImAxis_Y1:y_label=label
        return setup_axis(axis,label,flags)
    def limits(*args,**kwargs):
        result=setup_limits(*args,**kwargs)
        if y_label==STATS_FIELDS_NAMES['goodput']:
            directions=['down'] if demo.cfg.stats_plotting_mode_i==1 else ['up'] if demo.cfg.stats_plotting_mode_i==2 else ['down','up']
            upper=max(STATS_FIELDS_RANGES['goodput_'+d][1] for d in directions)
            plot.SetupAxisLimits(plot.ImAxis_Y1,0,upper,cond=plot.ImPlotCond_Always)
        return result
    # Scope the adaptation to this synchronous call, including exception exits.
    plot.SetupAxis,plot.SetupAxesLimits=axis,limits
    try:
        original()
    finally:
        plot.SetupAxis,plot.SetupAxesLimits=setup_axis,setup_limits


def _draw(demo, original):
    """Keep an empty stats panel visible while the original has no history."""
    import polyscope as ps
    import polyscope.imgui as psim
    import polyscope.implot as plot

    scale = demo.main.ui_scale
    viewport = ps.get_window_size()
    demo.plots_size = compact_size(viewport, scale, len(demo.cfg.stats_to_plot))
    _draw_original_with_rate_axis(demo,original)
    # Append the operating mode to the existing controls, so noise controls
    # are not mistaken for an active link-budget/SINR model.
    psim.Begin('Sionna Research Kit',open=True)
    psim.Text('CIR: normalized taps; '+('GUI noise enabled' if getattr(demo,'b01_noise_enabled',False) else 'added noise fixed to 0'))
    psim.Text('Stats: E2 UL PUSCH SNR; MAC filtered BLER')
    psim.End()
    if demo.stats_history or demo.cfg.stats_plotting_mode_i == 0 or demo.batch_cir_exporter is not None:
        return
    fields = demo.cfg.stats_to_plot
    if not fields:
        return
    width, height = demo.plots_size[0]*scale, len(fields)*demo.plots_size[1]*scale
    psim.SetNextWindowSize((width, height))
    psim.SetNextWindowPos((max(0,viewport[0]-width-10*scale),max(0,viewport[1]-height-10*scale)))
    psim.Begin('UE Stats', open=True, flags=demo.plots_windows_flags)
    messages = {'waiting': 'Waiting for E2 UE measurements', 'no_ue': 'E2: no UE measurements',
                'stale': 'E2 measurements stale - waiting', 'timeout': 'No E2 statistics received - waiting'}
    psim.Text(messages.get(getattr(demo,'b01_stats_status','waiting'), 'Waiting for E2 UE measurements'))
    if plot.BeginSubplots('E2 statistics', rows=len(fields), cols=1,
                          size=(max(100,width-16*scale), max(50,height-35*scale)), flags=plot.ImPlotSubplotFlags_LinkCols):
        for i, field in enumerate(fields):
            if plot.BeginPlot('##b01-empty-'+field, flags=plot.ImPlotFlags_NoLegend):
                plot.SetupAxis(plot.ImAxis_Y1, label=STATS_FIELDS_NAMES[field], flags=demo.plots_axes_flags)
                plot.SetupAxis(plot.ImAxis_X1, label='Time (s, relative)' if i==len(fields)-1 else '', flags=demo.plots_axes_flags)
                directions = ['down'] if demo.cfg.stats_plotting_mode_i==1 else ['up'] if demo.cfg.stats_plotting_mode_i==2 else ['down','up']
                bounds = [STATS_FIELDS_RANGES[field+'_'+d] for d in directions]
                low, high = min(x[0] for x in bounds), max(x[1] for x in bounds)
                pad = .05*(high-low)
                plot.SetupAxesLimits(x_min=-demo.cfg.stats_max_entries/demo.cfg.stats_frequency_hz,
                                     x_max=0,y_min=low-pad,y_max=high+pad)
                if field=='goodput':
                    plot.SetupAxisLimits(plot.ImAxis_Y1,0,high,cond=plot.ImPlotCond_Always)
                plot.EndPlot()
        plot.EndSubplots()
    psim.End()
