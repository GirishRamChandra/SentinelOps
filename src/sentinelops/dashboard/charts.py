"""Plotly figures over observable fixture and experiment data."""

import plotly.graph_objects as go

from sentinelops.dashboard.backend import SERVICES

BLUE = "#428cff"
GREEN = "#3dd6a0"
AMBER = "#f0b451"
RED = "#ff6e84"
ARM_COLORS = ("#7792ae", "#a79be8", "#37c8c5", "#f0b451", BLUE)
HEALTH = (
    "connected",
    "config_valid",
    "release_healthy",
    "process_healthy",
    "policy_valid",
    "capacity_normal",
)
POSITIONS = {
    "monitor": (0, 2),
    "deploy": (0, 0),
    "gateway": (1, 1),
    "auth": (2, 1.8),
    "backend": (2, 0.3),
    "cache": (3, 0),
    "worker": (3, 1),
    "database": (3, 2),
}


def healthy(state):
    return all(state.get(key, False) for key in HEALTH)


def theme(fig, height=300):
    fig.update_layout(
        height=height,
        paper_bgcolor="#101a28",
        plot_bgcolor="#101a28",
        font={"family": "Inter, system-ui, sans-serif", "color": "#cad8ec", "size": 12},
        margin={"l": 22, "r": 22, "t": 20, "b": 25},
        hoverlabel={"bgcolor": "#15253a", "font_color": "#edf5ff"},
        xaxis={"gridcolor": "#203047", "zerolinecolor": "#344861"},
        yaxis={"gridcolor": "#203047", "zerolinecolor": "#344861"},
    )
    return fig


def topology(states, focus):
    fig = go.Figure()
    xs, ys, labels, colors, sizes = [], [], [], [], []
    for item in states:
        name = item["service"]
        x, y = POSITIONS[name]
        is_healthy = healthy(item)
        xs.append(x)
        ys.append(y)
        labels.append(f"{SERVICES[name]} · {'Healthy' if is_healthy else 'Degraded'}")
        colors.append(GREEN if is_healthy else RED)
        sizes.append(21 if name == focus else 14)
        for peer in item["dependencies"]:
            tx, ty = POSITIONS[peer]
            fig.add_annotation(
                x=tx,
                y=ty,
                ax=x,
                ay=y,
                xref="x",
                yref="y",
                axref="x",
                ayref="y",
                text="",
                showarrow=True,
                arrowhead=2,
                arrowsize=1,
                arrowwidth=1.4,
                standoff=11,
                startstandoff=8,
                arrowcolor=BLUE if focus in (name, peer) else "#334963",
            )
    fig.add_scatter(
        x=xs,
        y=ys,
        mode="markers+text",
        text=[SERVICES[item["service"]] for item in states],
        textposition="top center",
        hovertext=labels,
        hoverinfo="text",
        marker={"size": sizes, "color": colors, "line": {"width": 2, "color": "#16283c"}},
    )
    theme(fig, 330)
    fig.update_layout(
        xaxis={"visible": False, "range": [-0.48, 3.55], "fixedrange": True},
        yaxis={"visible": False, "range": [-0.35, 2.55], "fixedrange": True},
        showlegend=False,
    )
    return fig


def signal_chart(records, selected, unit):
    fig = go.Figure()
    names = {"cpu": "CPU", "memory": "Memory", "latency": "Latency", "errors": "Errors"}
    for index, key in enumerate(selected):
        items = [
            row for row in records if row.evidence_type == key and row.attributes.value is not None
        ]
        if items:
            fig.add_scatter(
                x=[row.observed_at for row in items],
                y=[row.attributes.value for row in items],
                name=names[key],
                mode="lines+markers",
                line={"color": (BLUE, GREEN)[index]},
                customdata=[row.evidence_id for row in items],
                hovertemplate=f"%{{y}} {unit}<br>%{{x}}<br>%{{customdata}}<extra></extra>",
            )
    theme(fig, 220)
    fig.update_layout(
        legend={"orientation": "h", "y": 1.06},
        yaxis_title=unit,
        xaxis={"type": "date", "gridcolor": "#203047", "nticks": 4},
    )
    return fig


def arm_chart(arms, values, labels, title, rate=False):
    fig = go.Figure(
        go.Bar(
            x=values,
            y=arms,
            orientation="h",
            marker_color=[
                ARM_COLORS[4] if arm == "Full SentinelOps" else ARM_COLORS[0] for arm in arms
            ],
            text=labels,
            textposition="auto",
            hovertemplate="%{y}<br>%{text}<extra></extra>",
        )
    )
    theme(fig, 320)
    fig.update_layout(
        yaxis={"autorange": "reversed", "automargin": True},
        xaxis_title=title,
        margin={"l": 32, "r": 24, "t": 18, "b": 57},
    )
    if rate:
        fig.update_xaxes(tickformat=".0%", range=[0, 1.10])
    return fig


def paired_chart(names, values, bounds, *, percentage=True):
    fig = go.Figure(
        go.Scatter(
            x=values,
            y=names,
            mode="markers",
            marker={"size": 11, "color": BLUE},
            error_x={
                "type": "data",
                "symmetric": False,
                "array": [high - point for point, (_, high) in zip(values, bounds, strict=True)],
                "arrayminus": [point - low for point, (low, _) in zip(values, bounds, strict=True)],
                "color": "#8db8ff",
                "thickness": 2,
            },
            hovertemplate=(
                "%{y}<br>%{x:+.1%}<extra></extra>"
                if percentage
                else "%{y}<br>%{x:+.2f} s<extra></extra>"
            ),
        )
    )
    theme(fig, 260)
    fig.add_vline(x=0, line_dash="dot", line_color="#6f829a")
    fig.update_layout(
        xaxis_title="Full minus comparator" if percentage else "Full minus comparator (seconds)",
        xaxis_tickformat=".0%" if percentage else ".2f",
        yaxis={"automargin": True},
        margin={"l": 32, "r": 30, "t": 20, "b": 57},
    )
    return fig
