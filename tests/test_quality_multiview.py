from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")


def test_quality_bar_wired():
    assert 'id="qualityBar"' in HTML
    assert "function renderQualityBar(inst)" in HTML and "renderQualityBar(inst);" in HTML
    assert "inst.currentLevel = idx;" in HTML
    assert "Hls.Events.LEVEL_SWITCHED" in HTML
    assert "renderQualityBar(null);" in HTML          # dọn khi đóng player


def test_multiview_light_gated_and_multi_layout():
    assert ".filter(hasWatchableStream)" in HTML and "function mvBuildCandidates()" in HTML
    seg = HTML[HTML.index("function mvAttach"):HTML.index("async function mvPlay")]
    assert "enableWorker: false" in seg and "lowLatencyMode: false" in seg
    assert "maxBufferLength: mvN >= 4 ? 10 : 20" in seg
    assert "nextCdnHost(url, tried)" in seg and "swapAudioCodec" in seg
    # cổng cấu hình: 4 ô cần >=1100px + >=4 nhân (+RAM>=4 nếu biết); 6 ô cần >=1500px + >=8 nhân (+RAM>=8 nếu biết)
    assert "function mvMaxCells()" in HTML and "w < 700" in HTML
    assert "w >= 1100 && cores >= 4 && (!mem || mem >= 4)" in HTML
    assert "w >= 1500 && cores >= 8 && (!mem || mem >= 8)" in HTML
    assert "const n = [6, 4, 2].find((x) => x <= saved && x <= cap) || 2;" in HTML
    assert "function closeMultiView()" in HTML and "mvState[i].token++; mvDestroy(i); mvStatus(i, \"\");" in HTML


def test_multiview_pauses_in_background_and_has_per_cell_controls():
    assert "function mvSetActive(active)" in HTML
    assert "st.hls.stopLoad(); v.pause();" in HTML and "st.hls.startLoad(-1)" in HTML
    assert 'document.addEventListener("visibilitychange"' in HTML
    assert 'id="mvMuteAll"' in HTML and "mvAudio = -1; mvApplyAudio();" in HTML
    assert 'bR.title = "Tải lại riêng ô này"' in HTML
    assert 'id="mvLayouts"' in HTML and 'data-n="6"' in HTML


def test_multiview_never_uses_innerhtml_for_data():
    seg = HTML[HTML.index("// ---- MultiView 2/4/6"):HTML.index("// ---- Xem gần đây")]
    assert "innerHTML" not in seg


def test_multiview_available_on_small_devices_via_explicit_opt_in():
    assert "function mvBaseCells()" in HTML and "let mvForced = false;" in HTML
    assert "function mvMaxCells() { const c = mvBaseCells(); return c >= 2 ? c : (mvForced ? 2 : 0); }" in HTML
    assert 'id="mvForce"' in HTML and "mvForced = true; openMultiView();" in HTML
    assert 'btn.style.display = mvAllowed() ? "" : "none"' not in HTML      # nút không còn bị ẩn
    assert ".mv-cell { min-height: 42vh; }" in HTML


def test_multiview_single_select_lists_match_blv_and_source():
    assert "function mvOptLabel(m, s, state)" in HTML and "function mvBuildOptions()" in HTML
    assert "parts.push(blv);" in HTML and "SRC_LABELS[m._source || \"\"]" in HTML
    seg = HTML[HTML.index("function mvMakeCell"):HTML.index("function mvLayout")]
    assert '"mvStream"' not in seg and "bar.append(selM, bA, bR);" in seg   # không còn hộp BLV riêng
    assert "mvPlay(i, Number(selM.value));" in seg and "selM.addEventListener(\"change\"" in seg
