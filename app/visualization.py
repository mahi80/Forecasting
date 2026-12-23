"""Plotly forecast and SHAP views."""
import json
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

def forecast_chart(prepared_path,target,results,approved_model=None):
    frame=pd.read_csv(prepared_path,index_col=0,parse_dates=True)
    chosen=next((r for r in results if r.get("model")==approved_model),None)
    if chosen is None:
        chosen=next((r for r in results if r.get("forecast")),None)
    fig=go.Figure()
    fig.add_trace(go.Scatter(x=frame.index,y=frame[target],name="Observed history",mode="lines"))
    if chosen and chosen.get("forecast"):
        freq=pd.infer_freq(frame.index)
        if freq:
            future_idx=pd.date_range(frame.index[-1],periods=len(chosen["forecast"])+1,freq=freq)[1:]
        else:
            delta=frame.index[-1]-frame.index[-2]
            future_idx=[frame.index[-1]+delta*(i+1) for i in range(len(chosen["forecast"]))]
        if chosen.get("lower") and chosen.get("upper"):
            fig.add_trace(go.Scatter(x=list(future_idx)+list(future_idx[::-1]),
                y=list(chosen["upper"])+list(chosen["lower"][::-1]),fill="toself",
                fillcolor="rgba(59,130,246,.16)",line={"color":"rgba(255,255,255,0)"},
                name="Prediction interval",hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=future_idx,y=chosen["forecast"],name=f"Forecast · {chosen['model']}",mode="lines+markers"))
    fig.update_layout(title=f"Forecast for {target}",xaxis_title="Time",yaxis_title=target,
                      template="plotly_white",height=430,legend={"orientation":"h","y":1.12})
    return fig.to_html(full_html=False,include_plotlyjs="cdn")

def explainability_chart(results,approved_model=None):
    chosen=next((r for r in results if r.get("model")==approved_model),None)
    if chosen is None:
        chosen=next((r for r in results if r.get("explainability")),None)
    if not chosen or not chosen.get("explainability"):
        return "<div class='alert alert-secondary'>SHAP / feature explanation is not available for the selected model. Select a tree model and install shap; permutation importance is used as a fallback.</div>"
    vals=chosen["explainability"][:20]
    fig=go.Figure(go.Bar(x=[v["mean_abs_shap"] for v in vals],y=[v["feature"] for v in vals],orientation="h"))
    fig.update_layout(title=f"Feature impact · {chosen['model']}",xaxis_title="Mean absolute contribution / importance",
                      yaxis={"autorange":"reversed"},template="plotly_white",height=430)
    return fig.to_html(full_html=False,include_plotlyjs=False)

def forecast_csv(prepared_path,target,results,approved_model):
    chosen=next((r for r in results if r.get("model")==approved_model),None)
    if not chosen: raise ValueError("Approved model forecast is not available.")
    frame=pd.read_csv(prepared_path,index_col=0,parse_dates=True)
    freq=pd.infer_freq(frame.index)
    if freq: idx=pd.date_range(frame.index[-1],periods=len(chosen["forecast"])+1,freq=freq)[1:]
    else:
        delta=frame.index[-1]-frame.index[-2]; idx=[frame.index[-1]+delta*(i+1) for i in range(len(chosen["forecast"]))]
    lower=chosen.get("lower"); upper=chosen.get("upper")
    empty=[None]*len(idx)
    return pd.DataFrame({"timestamp":idx,"target":target,"model":approved_model,
        "forecast":chosen["forecast"],"lower_80":lower if lower is not None else empty,
        "upper_80":upper if upper is not None else empty})
