// Bản tham chiếu CŨ (O(trận × mục)) của findScoreOverlay — chỉ dùng để so kết quả trong test_score_overlay_perf.py
    function normScoreKey(s) {
      return String(s || "")
        .toLowerCase()
        .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
        .replace(/[^a-z0-9]+/g, " ")
        .trim();
    }
    /** Khóa nới lỏng: mở viết tắt, bỏ FC/SC và chữ lót 1 ký tự. Giữ W, B, U19, II, Res (đội khác nhau) */
    const TEAM_ABBR = { dep: "deportivo", atl: "atletico", utd: "united" };
    const TEAM_NOISE = new Set(["fc", "sc", "cf", "afc"]);
    function looseTeamKey(s) {
      return normScoreKey(s).split(" ")
        .map((w) => TEAM_ABBR[w] || w)
        .filter((w) => !TEAM_NOISE.has(w) && (w.length > 1 || w === "w" || w === "b" || /\d/.test(w)))
        .join(" ");
    }
    function findScoreOverlay(m) {
      if (!scoreOverlay.length) return null;
      const h = normScoreKey((m.home_team && m.home_team.name) || m.home_team_name);
      const a = normScoreKey((m.away_team && m.away_team.name) || m.away_team_name);
      if (!h || !a || h.length < 2 || a.length < 2) return null;
      const sp = typeof sportSlug === "function" ? sportSlug(m) : (m.sport_slug || "");
      if (sp !== "football") return null;
      let matchTs = NaN;
      try {
        const iso = m.start_time || m.startTime;
        if (iso) matchTs = Date.parse(iso);
      } catch (_) {}
      const leagueM = normScoreKey(m.tournament_name || m.league || "");
      const candidates = [];
      const loose = [];
      const lh = looseTeamKey(h), la = looseTeamKey(a);
      for (const it of scoreOverlay) {
        const ih = normScoreKey(it.home);
        const ia = normScoreKey(it.away);
        if (!ih || !ia) continue;
        const direct = ih === h && ia === a;
        const swapped = ih === a && ia === h;
        let looseSwapped = false;
        if (!direct && !swapped) {
          const kh = looseTeamKey(ih), ka = looseTeamKey(ia);
          const d = !!lh && !!la && kh === lh && ka === la;
          looseSwapped = !!lh && !!la && kh === la && ka === lh;
          if (!d && !looseSwapped) continue;
          if (!Number.isFinite(matchTs) || !leagueM) continue;
        }
        if (Number.isFinite(matchTs) && it.date) {
          const d1 = Date.parse(String(it.date).slice(0, 10) + "T12:00:00Z");
          if (!Number.isFinite(d1) || Math.abs(matchTs - d1) > 36 * 3600e3) continue;
        } else if (Number.isFinite(matchTs) && !it.date) {
          continue;
        }
        const leagueS = normScoreKey(it.league || "");
        if ((leagueM && !leagueS) || (!leagueM && leagueS)) continue;
        if (leagueM && leagueS) {
          const tm = new Set(leagueM.split(" ").filter((w) => w.length > 2));
          const ts = new Set(leagueS.split(" ").filter((w) => w.length > 2));
          let overlap = false;
          for (const w of tm) if (ts.has(w)) { overlap = true; break; }
          if (!overlap) continue;
        }
        if (direct || swapped) candidates.push({ item: it, swapped: !!swapped });
        else loose.push({ item: it, swapped: looseSwapped });
      }
      const pool = candidates.length ? candidates : loose;
      if (pool.length !== 1) return null;
      return pool[0];
    }
