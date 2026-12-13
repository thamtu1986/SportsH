from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")


def test_quality_bar_wired():
    assert 'id="qualityBar"' in HTML
    assert "function renderQualityBar(inst)" in HTML and "renderQualityBar(inst);" in HTML
    assert "inst.currentLevel = idx;" in HTML
    assert "Hls.Events.LEVEL_SWITCHED" in HTML
    assert "renderQualityBar(null);" in HTML          # dọn khi đóng player


def test_multiview_is_live_only_light_and_gated():
    assert ".filter(hasWatchableStream)" in HTML and "function mvBuildCandidates()" in HTML
    seg = HTML[HTML.index("function mvAttach"):HTML.index("async function mvPlay")]
    assert "enableWorker: false" in seg and "lowLatencyMode: false" in seg and "maxBufferLength: 20" in seg
    assert "nextCdnHost(url, tried)" in seg and "swapAudioCodec" in seg
    assert "function mvAllowed()" in HTML and "window.innerWidth < 700" in HTML
    assert "deviceMemory <= 2" in HTML and "hardwareConcurrency <= 2" in HTML
    assert "function closeMultiView()" in HTML and "mvState[i].token++; mvDestroy(i);" in HTML


def test_multiview_never_uses_innerhtml_for_data():
    seg = HTML[HTML.index("// ---- MultiView 2 ô"):HTML.index("// ---- Xem gần đây")]
    assert "innerHTML" not in seg


def test_multiview_any_match_with_a_link_grouped_by_state():
    seg = HTML[HTML.index("const MV_GROUPS"):HTML.index("function mvStatus")] if "function mvStatus" in HTML[HTML.index("const MV_GROUPS"):] else HTML
    assert 'const MV_GROUPS = [["live", "Đang diễn ra"], ["soon", "Sắp diễn ra (đã có link)"], ["done", "Đã kết thúc"]];' in HTML
    assert 'document.createElement("optgroup")' in HTML
