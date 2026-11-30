from app.main import metrics, telemetry_summary
from app.telemetry import (
    get_telemetry_summary,
    inc_counter,
    observe_duration,
    render_prometheus_metrics,
    trace_span,
)


def test_prometheus_metrics_render_and_summary():
    inc_counter("ripplegraph_test_counter", {"env": "test"}, 2.0)
    observe_duration("ripplegraph_test_duration_seconds", 0.25)

    with trace_span("unit_test_op", {"project": "demo"}):
        pass

    text = render_prometheus_metrics()
    assert "# TYPE ripplegraph_test_counter counter" in text
    assert 'ripplegraph_test_counter{env="test"}' in text
    assert "ripplegraph_test_duration_seconds_count" in text
    assert "ripplegraph_unit_test_op_duration_seconds_count" in text

    summary = get_telemetry_summary()
    assert summary["recent_spans"][0]["operation"] == "unit_test_op"
    assert summary["recent_spans"][0]["status"] == "ok"


def test_metrics_and_telemetry_endpoints():
    resp = metrics()
    assert resp.status_code == 200
    assert "text/plain" in resp.media_type

    summary = telemetry_summary()
    assert "counters" in summary
    assert "timings" in summary
    assert "recent_spans" in summary
