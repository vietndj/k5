# -*- coding: utf-8 -*-
"""Chuyển thành phẩm K5 thành dự án nháp CapCut (không render): hình, tiếng nói, nhạc, phụ đề, tiêu đề, thẻ kết thúc.

Nguồn: <video>.timeline.json (máy ghi khi dựng), ke_hoach_*.json, hoặc một file video bất kỳ (dự án 1 đoạn).
"""
from __future__ import annotations
import copy, hashlib, json, os, re, shutil, subprocess, sys, time, unicodedata, uuid
from pathlib import Path

import nen

MAU = Path(__file__).resolve().parent / "capcut" / "mau.json"
PHONG = nen.GOI / "may" / "edit" / "assets" / "fonts"
PHONG_CHU = {"thuong": ("BeVietnamPro-Medium.ttf", "Be Vietnam Pro Medium"), "dam": ("BeVietnamPro-Bold.ttf", "Be Vietnam Pro Bold"),
             "chan": ("Spectral-SemiBold.ttf", "Spectral SemiBold")}
TAT_MAU = ("enable_lut", "enable_adjust", "enable_hsl", "enable_color_curves", "enable_hsl_curves", "enable_color_wheels", "enable_smart_color_adjust",
           "enable_color_match_adjust", "enable_color_correct_adjust", "enable_adjust_mask", "enable_color_adjust_pro")
TI_LE = {(1080, 1920): "9:16", (1920, 1080): "16:9", (1080, 1080): "1:1", (1080, 1350): "4:5"}


def tim_thu_muc():
    """Thư mục chứa dự án CapCut trên máy này, hoặc None nếu máy chưa có CapCut. Không tự tạo thư mục."""
    if os.environ.get("K5_CAPCUT_DIR"):
        p = Path(os.environ["K5_CAPCUT_DIR"]).expanduser()
        return p if p.is_dir() else None
    duoi = Path("CapCut") / "User Data" / "Projects" / "com.lveditor.draft"
    if os.name == "nt":
        ds = [Path(os.environ[k]) / duoi for k in ("LOCALAPPDATA", "APPDATA") if os.environ.get(k)]
        ds.append(Path.home() / "AppData" / "Local" / duoi)
    else:
        ds = [Path.home() / "Movies" / duoi, Path.home() / "Library" / "Containers" / "com.lemon.lvoverseas" / "Data" / "Movies" / duoi]
    return next((p for p in ds if p.is_dir()), None)


def _id(): return str(uuid.uuid4()).upper()


def _us(giay): return int(round(round(float(giay) * 30) / 30 * 1_000_000))


def _nfc(s): return unicodedata.normalize("NFC", str(s or "")).strip()


def _dai(f):
    """Độ dài (giây) của file tiếng hoặc hình."""
    if nen.FP:
        r = nen.chay([nen.FP, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", f], kiem=False)
        try: return float(r.stdout.decode().strip())
        except ValueError: pass
    t = nen.chay([nen.FF, "-hide_banner", "-i", f], kiem=False).stderr.decode("utf-8", "replace")
    g = re.search(r"Duration: (\d+):(\d+):([\d.]+)", t)
    return int(g[1]) * 3600 + int(g[2]) * 60 + float(g[3]) if g else 0.0


# ───────────────────────────── đọc nguồn ─────────────────────────────
def doc_nguon(nguon):
    """-> timeline dict (cùng dạng <video>.timeline.json)."""
    p = Path(nguon).expanduser()
    if not p.exists(): raise SystemExit(f"Không thấy: {p}")
    if p.name.endswith(".timeline.json"): return nen.doc(p)
    if p.suffix.lower() == ".json":
        stem = p.stem[len("ke_hoach_"):] if p.stem.startswith("ke_hoach_") else p.stem
        for v in (nen.lam_viec() / "Video_Xong" / f"{stem}.mp4", p.parent.parent / "Video_Xong" / f"{stem}.mp4"):
            if v.with_suffix(".timeline.json").is_file(): return nen.doc(v.with_suffix(".timeline.json"))
            if v.is_file(): return doc_nguon(v)
        raise SystemExit(f"Kế hoạch {p.name} chưa dựng ra video (không thấy Video_Xong/{stem}.mp4). Dựng trước: k5 dung \"{p}\"")
    if p.with_suffix(".timeline.json").is_file(): return nen.doc(p.with_suffix(".timeline.json"))
    t = nen.xem(p)
    if not t: raise SystemExit(f"Không đọc được video: {p}")
    f = str(p.resolve())
    return dict(video=f, W=t["w"], H=t["h"], fps=30, dai=t["dai"], hinh=[dict(file=f, w=t["w"], h=t["h"], tu=0, dai=t["dai"], vao=0, crop=None, tram=False)],
                noi=[], noi_tron=None, nhac=None, phu_de=[], tieu_de=None, ket_thuc=None, mot_doan=True)


# ───────────────────────────── crop -> scale + transform ─────────────────────────────
def doi_crop(w, h, W, H, crop):
    """CapCut tự 'vừa khung' nguồn w×h vào khung W×H (thu sao cho lọt hết). Từ ô cắt (cw,ch,x,y) trong hình gốc
    tính hệ số phóng thêm và vị trí tâm (theo nửa bề rộng/cao khung, y dương là lên trên)."""
    vua = min(W / w, H / h)
    if not crop: return 1.0, 0.0, 0.0
    cw, ch, x, y = crop["cw"], crop["ch"], crop["x"], crop["y"]
    S = max(W / cw, H / ch)                       # phóng để ô cắt phủ kín khung
    dx = w / 2 - (x + cw / 2); dy = h / 2 - (y + ch / 2)   # tâm hình gốc lệch so với tâm ô cắt (px gốc, y xuống)
    return round(S / vua, 6), round(dx * S / (W / 2), 6), round(-dy * S / (H / 2), 6)


# ───────────────────────────── ghi dự án ─────────────────────────────
class _Viet:
    def __init__(self, mau, W, H, dai, thu_muc, chep):
        self.m, self.W, self.H, self.thu_muc, self.chep = mau, W, H, thu_muc, chep
        d = copy.deepcopy(mau["draft_info"]); self.tl_id = _id()
        d.update(id=self.tl_id, fps=30.0, duration=_us(dai), canvas_config=dict(width=W, height=H, ratio=TI_LE.get((W, H), "original"), background=None), tracks=[])
        for k in ("platform", "last_modified_platform"):
            d[k].update(os="windows" if os.name == "nt" else "mac")
        self.d = d; self.goc = {}; self.vat = {}

    def duong(self, f):
        """Đường dẫn media trong dự án: trỏ thẳng file gốc, hoặc chép vào Resources khi CapCut chạy trong hộp cát (Mac App Store)."""
        f = Path(f).resolve()
        if not self.chep: return str(f)
        if str(f) in self.goc: return self.goc[str(f)]
        dich = self.thu_muc / "Resources" / "local_media" / f"{hashlib.sha1(str(f).encode()).hexdigest()[:8]}_{f.name}"
        dich.parent.mkdir(parents=True, exist_ok=True)
        if not dich.exists():
            if sys.platform == "darwin" and subprocess.run(["cp", "-c", str(f), str(dich)], capture_output=True).returncode == 0: pass
            else: shutil.copy2(f, dich)
        self.goc[str(f)] = str(dich); return str(dich)

    def _dang_ky(self, p, dai_us, w=0, h=0, loai="video"):
        if p in self.vat: return
        now = int(time.time())
        self.vat[p] = {"ai_group_type": "", "create_time": now, "duration": int(dai_us), "enter_from": 0, "extra_info": os.path.basename(p), "file_Path": p,
                       "height": int(h), "id": _id(), "import_time": now, "import_time_ms": now * 1000, "item_source": 1, "material_color_tag": "", "md5": "",
                       "metetype": loai, "roughcut_time_range": {"duration": int(dai_us), "start": 0}, "sub_time_range": {"duration": -1, "start": -1}, "type": 0, "width": int(w)}

    def hinh(self, f, w, h, dai_nguon, vao, dai, tu, am_luong, scale, tx, ty, chi_so=0):
        p = self.duong(f); dn = _us(dai_nguon); self._dang_ky(p, dn, w, h)
        M = self.d["materials"]; mid = _id(); d_us = max(33333, _us(vao + dai) - _us(vao))
        s0 = max(0, min(max(0, dn - d_us), _us(tu)))
        vm = copy.deepcopy(self.m["tpl_vid_mat"])
        vm.update(id=mid, unique_id=hashlib.md5((p + mid).encode()).hexdigest(), type="video", path=p, material_name=os.path.basename(p), duration=dn,
                  width=int(w), height=int(h), has_audio=True, color_correct_alg_result="")
        M["videos"].append(vm)
        ids = [_id() for _ in range(4)]
        M["speeds"].append({"id": ids[0], "type": "speed", "mode": 0, "speed": 1.0, "curve_speed": None})
        M["canvases"].append({"id": ids[1], "type": "canvas_color", "color": "", "blur": 0.0, "image": "", "album_image": "", "image_id": "", "image_name": "", "source_platform": 0, "team_id": ""})
        M["sound_channel_mappings"].append({"id": ids[2], "type": "none", "audio_channel_mapping": 0, "is_config_open": False})
        M["vocal_separations"].append({"id": ids[3], "type": "vocal_separation", "choice": 0, "removed_sounds": [], "time_range": None, "production_path": "", "final_algorithm": "", "enter_from": ""})
        sg = copy.deepcopy(self.m["tpl_vid_seg"])
        sg.update(id=_id(), material_id=mid, extra_material_refs=ids, hdr_settings=None, hdr_vivid_settings=None, color_correct_alg_result="", segment_color_tag="",
                  source_timerange={"start": s0, "duration": d_us}, target_timerange={"start": _us(vao), "duration": d_us}, speed=1.0, volume=float(am_luong),
                  last_nonzero_volume=1.0, render_index=chi_so, track_render_index=chi_so, visible=True, keyframe_refs=[], common_keyframes=[],
                  uniform_scale={"on": True, "value": float(scale)})
        for k in TAT_MAU: sg[k] = False
        sg["clip"].update(scale={"x": float(scale), "y": float(scale)}, transform={"x": float(tx), "y": float(ty)}, rotation=0.0, alpha=1.0)
        return sg

    def tieng(self, f, vao, dai, tu, am_luong, chi_so):
        p = self.duong(f); dn = _us(_dai(f)); self._dang_ky(p, dn, loai="music")
        M = self.d["materials"]; mid = _id(); d_us = max(33333, min(dn - _us(tu), _us(vao + dai) - _us(vao)))
        am = copy.deepcopy(self.m["tpl_aud_mat"])
        am.update(id=mid, unique_id=hashlib.md5((p + mid).encode()).hexdigest(), type="extract_music", name=os.path.basename(p), duration=dn, path=p,
                  category_name="local", local_material_id="")
        M["audios"].append(am)
        ids = [_id() for _ in range(6)]
        M["speeds"].append({"id": ids[0], "type": "speed", "mode": 0, "speed": 1.0, "curve_speed": None})
        M["placeholder_infos"].append({"id": ids[1], "type": "placeholder_info", "meta_type": "none", "res_path": "", "res_text": "", "error_path": "", "error_text": ""})
        M["beats"].append({"id": ids[2], "type": "beats", "enable_ai_beats": False, "gear": 404, "gear_count": 0, "mode": 404, "user_beats": [], "user_delete_ai_beats": None,
                           "ai_beats": {"melody_url": "", "melody_path": "", "beats_url": "", "beats_path": "", "melody_percents": [0.0], "beat_speed_infos": []}})
        M["sound_channel_mappings"].append({"id": ids[3], "type": "none", "audio_channel_mapping": 0, "is_config_open": False})
        M["loudnesses"].append({"id": ids[4], "type": "loudness", "enable": False, "time_range": None, "file_id": "", "target_loudness": 0.0, "loudness_param": None})
        M["vocal_separations"].append({"id": ids[5], "type": "vocal_separation", "choice": 0, "removed_sounds": [], "time_range": None, "production_path": "", "final_algorithm": "", "enter_from": ""})
        sg = copy.deepcopy(self.m["tpl_aud_seg"])
        sg.update(id=_id(), material_id=mid, extra_material_refs=ids, source_timerange={"start": _us(tu), "duration": d_us}, target_timerange={"start": _us(vao), "duration": d_us},
                  volume=float(am_luong), last_nonzero_volume=1.0, render_index=0, track_render_index=chi_so, visible=True, keyframe_refs=[], common_keyframes=[])
        return sg

    def chu(self, noi_dung, vao, dai, y, co, phong, mau_chu=(1, 1, 1), vien=True, nen_=None, la_phu_de=False, chi_so=14000):
        noi_dung = _nfc(noi_dung); fp, ten_phong = phong
        kieu = {"fill": {"content": {"solid": {"color": list(mau_chu)}, "render_type": "solid"}}, "range": [0, len(noi_dung)], "size": float(co), "useLetterColor": True,
                "font": {"path": fp, "id": ""}}
        if vien: kieu["strokes"] = [{"content": {"solid": {"alpha": 1.0, "color": [0, 0, 0]}}, "width": 0.08}]
        tid, aid = _id(), _id()
        tm = copy.deepcopy(self.m["tpl_sub_mat" if la_phu_de else "tpl_txt_mat"])
        hex_ = "#%02X%02X%02X" % tuple(int(round(v * 255)) for v in mau_chu)
        tm.update(id=tid, type="subtitle" if la_phu_de else "text", recognize_text=noi_dung if la_phu_de else "", base_content="",
                  content=json.dumps({"styles": [kieu], "text": noi_dung}, ensure_ascii=False), font_path=fp, font_title=ten_phong, font_name=ten_phong,
                  font_size=float(co), text_color=hex_, alignment=1, line_max_width=0.86, line_spacing=0.04, letter_spacing=0.0,
                  border_color="#000000" if vien else "", border_width=0.08 if vien else 0.0, border_alpha=1.0)
        if nen_:
            tm.update(check_flag=7 | 16 | (8 if vien else 0), background_style=1, background_color=nen_[0], background_alpha=float(nen_[1]), background_round_radius=0.3,
                      background_width=0.2, background_height=0.24, background_vertical_offset=0.0, background_horizontal_offset=0.0, background_fill="")
        else:
            tm.update(check_flag=7 | (8 if vien else 0), background_style=0, background_alpha=1.0)
        self.d["materials"]["texts"].append(tm)
        self.d["materials"]["material_animations"].append({"id": aid, "type": "sticker_animation", "animations": [], "multi_language_current": "none"})
        sg = copy.deepcopy(self.m["tpl_sub_seg" if la_phu_de else "tpl_txt_seg"])
        sg.update(id=_id(), material_id=tid, extra_material_refs=[aid], source_timerange=None, target_timerange={"start": _us(vao), "duration": max(33333, _us(vao + dai) - _us(vao))},
                  render_index=chi_so, track_render_index=chi_so, visible=True, keyframe_refs=[], common_keyframes=[], uniform_scale={"on": True, "value": 1.0})
        sg["clip"].update(scale={"x": 1.0, "y": 1.0}, transform={"x": 0.0, "y": float(y)}, rotation=0.0, alpha=1.0)
        return sg

    def ray(self, loai, doan, co=0):
        if doan: self.d["tracks"].append({"id": _id(), "type": loai, "flag": co, "attribute": 0, "segments": doan})


def _ten_moi(goc, ten):
    ten = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", _nfc(ten)).strip() or "K5"
    da = set()
    rm = nen.doc(goc / "root_meta_info.json")
    da |= {x.get("draft_name") for x in rm.get("all_draft_store", []) if isinstance(x, dict)}
    t, k = ten, 2
    while (goc / t).exists() or t in da: t = f"{ten} ({k})"; k += 1
    return t


def tao_du_an(nguon, ten=None, goc=None):
    """Tạo dự án nháp trong thư mục CapCut. Trả dict(ten, thu_muc, draft_info)."""
    goc = Path(goc) if goc else tim_thu_muc()
    if not goc: raise RuntimeError("Máy chưa có CapCut (không thấy thư mục dự án CapCut).")
    tl = doc_nguon(nguon); mau = json.loads(MAU.read_text(encoding="utf-8"))
    W, H, dai = int(tl["W"]), int(tl["H"]), float(tl["dai"])
    ten = _ten_moi(goc, ten or ("K5 " + Path(tl.get("video") or "video").stem))
    du = goc / ten; du.mkdir(parents=True)
    chep = sys.platform == "darwin" and str(goc.resolve()).startswith(str((Path.home() / "Library" / "Containers").resolve()))
    v = _Viet(mau, W, H, dai, du, chep)
    try:
        # phông: chép vào dự án khi CapCut chạy trong hộp cát, còn lại trỏ thẳng file trong bộ cài
        phong = {k: (v.duong(PHONG / f), t) for k, (f, t) in PHONG_CHU.items()}
        doc_ = H > W
        co_noi = bool(tl.get("noi_tron")) and Path(tl["noi_tron"]).is_file()
        # 1. hình
        dai_nguon = {}
        ds = []
        for i, h in enumerate(tl["hinh"]):
            f = h["file"]
            if f not in dai_nguon: dai_nguon[f] = _dai(f) or h["tu"] + h["dai"]
            s, tx, ty = doi_crop(h["w"], h["h"], W, H, h.get("crop"))
            ds.append(v.hinh(f, h["w"], h["h"], dai_nguon[f], h["vao"], h["dai"], h["tu"], 0.0 if (co_noi or not tl.get("mot_doan")) else 1.0, s, tx, ty))
        v.ray("video", ds)
        # 2. tiếng nói đã trộn (một đoạn liền)
        if co_noi: v.ray("audio", [v.tieng(tl["noi_tron"], 0, dai, 0, 1.0, 1)])
        # 3. nhạc: bắt đầu từ nhac_tu, lặp lại nếu nhạc ngắn hơn video
        n = tl.get("nhac")
        if n and Path(n["file"]).is_file():
            dn = _dai(n["file"]); t, tu, doan = 0.0, float(n.get("nhac_tu", 0)) % max(dn, .1), []
            while t < dai - .05 and dn > .5 and len(doan) < 200:
                l = min(dn - tu, dai - t)
                if l > .05: doan.append(v.tieng(n["file"], t, l, tu, float(n.get("am_luong", 1.0)), 2))
                t += l; tu = 0.0
            v.ray("audio", doan)
        # 4. phụ đề (phông không chân), tiêu đề + thẻ kết thúc (Bold)
        y_pd = -0.46 if doc_ else -0.64; y_td = 0.66 if doc_ else 0.68
        v.ray("text", [v.chu(p["chu"], p["vao"], max(.1, p["ra"] - p["vao"]), y_pd, 9.0 if doc_ else 7.0, phong["thuong"], la_phu_de=True, chi_so=14010)
                       for p in tl.get("phu_de") or [] if _nfc(p.get("chu"))])
        the = []
        if tl.get("tieu_de") and _nfc(tl["tieu_de"]["chu"]):
            x = tl["tieu_de"]; the.append(v.chu(x["chu"], x["vao"], x["dai"], y_td, 11.0 if doc_ else 8.0, phong["dam"], (.08, .08, .08), False, ("#FFFFFF", .95), chi_so=14020))
        if tl.get("ket_thuc") and _nfc(tl["ket_thuc"]["chu"]):
            x = tl["ket_thuc"]; the.append(v.chu(x["chu"], x["vao"], x["dai"], y_td, 11.0 if doc_ else 8.0, phong["dam"], (1, 1, 1), False, ("#141414", .9), chi_so=14021))
        v.ray("text", the)
        _ghi(du, goc, ten, v, mau, dai, tl)
    except BaseException:
        shutil.rmtree(du, ignore_errors=True); raise
    return dict(ten=ten, thu_muc=str(du), draft_info=str(du / "draft_info.json"))


def _ghi(du, goc, ten, v, mau, dai, tl):
    for d in ("Timelines", "subdraft", "Resources/local_media", "adjust_mask", "color_match", "loudness", "matting", "qr_upload", "smart_crop", "video/figure_algorithm"):
        (du / d).mkdir(parents=True, exist_ok=True)
    viet = lambda p, o: Path(p).write_text(o if isinstance(o, str) else json.dumps(o, ensure_ascii=False), encoding="utf-8")
    now_us = int(time.time() * 1e6); draft_id = _id(); tl_id = v.tl_id
    bia = du / "draft_cover.jpg"
    try:
        nguon_bia = tl.get("video") if tl.get("video") and Path(tl["video"]).is_file() else tl["hinh"][0]["file"]
        nen.chay([nen.FF, "-y", "-v", "error", "-ss", f"{min(1.0, dai / 3):.2f}", "-i", nguon_bia, "-frames:v", "1", "-vf", "scale=360:-2", bia])
    except Exception: pass
    for f, o in (("attachment_editing.json", mau["attachment_editing"]), ("attachment_pc_common.json", mau["attachment_pc_common"]),
                 ("key_value.json", {}), ("draft_biz_config.json", {}), ("performance_opt_info.json", {"manual_cancle_precombine_segs": None, "need_auto_precombine_segs": []}),
                 ("draft_agency_config.json", {"is_auto_agency_enabled": False, "is_auto_agency_popup": False, "is_single_agency_mode": False, "marterials": None, "use_converter": False, "video_resolution": 720})):
        viet(du / f, o)
    viet(du / "draft_settings", f"[General]\ndraft_create_time={now_us // 1000000}\ndraft_last_edit_time={now_us // 1000000}\nreal_edit_keys=0\nreal_edit_seconds=0\n")
    d_tl = du / "Timelines" / tl_id
    for thu in (du, d_tl):
        (thu / "common_attachment").mkdir(parents=True, exist_ok=True)
        for f, o in mau["common_attachment"].items(): viet(thu / "common_attachment" / f, o)
    for f in ("attachment_editing.json", "attachment_pc_common.json"): shutil.copyfile(du / f, d_tl / f)
    if bia.is_file(): shutil.copyfile(bia, d_tl / "draft_cover.jpg")
    tho = json.dumps(v.d, ensure_ascii=False)
    for thu in (d_tl, du):
        for f in ("draft_info.json", "draft_info.json.bak", "template-2.tmp"): viet(thu / f, tho)
    ten_tl = "K5 - bản dựng"
    pj = copy.deepcopy(mau["project"]); pj.update(id=_id(), main_timeline_id=tl_id, create_time=now_us, update_time=now_us)
    pj["timelines"] = [dict(pj["timelines"][0], id=tl_id, name=ten_tl, create_time=now_us, update_time=now_us, is_marked_delete=False)]
    viet(du / "Timelines" / "project.json", pj); viet(du / "Timelines" / "project.json.bak", pj)
    viet(du / "timeline_layout.json", {"dockItems": [{"dockIndex": 0, "ratio": 1, "timelineIds": [tl_id], "timelineNames": [ten_tl]}], "layoutOrientation": 1})
    vat = list(v.vat.values()); dai_us = int(v.d["duration"])
    dm = copy.deepcopy(mau["draft_meta"])
    dm.update(draft_id=draft_id, draft_name=ten, draft_fold_path=str(du), draft_root_path=str(goc), draft_cover="draft_cover.jpg" if bia.is_file() else "",
              tm_draft_create=now_us, tm_draft_modified=now_us, tm_duration=dai_us)
    for x in dm.get("draft_materials", []): x["value"] = vat if x.get("type") == 0 else []
    viet(du / "draft_meta_info.json", dm); viet(du / "draft_meta_info.json.bak", dm)
    viet(du / "draft_virtual_store.json", {"draft_materials": [], "draft_virtual_store": [
        {"type": 0, "value": [{"creation_time": 0, "display_name": "", "filter_type": 0, "id": "", "import_time": 0, "import_time_us": 0, "material_color_tag": "", "sort_sub_type": 0, "sort_type": 0, "subdraft_filter_type": 0}]},
        {"type": 1, "value": [{"child_id": m["id"], "parent_id": ""} for m in vat]}, {"type": 2, "value": []}]})
    rp = goc / "root_meta_info.json"
    if rp.is_file():   # để dự án hiện ngay trong danh sách CapCut
        rm = nen.doc(rp); ds = [x for x in rm.get("all_draft_store", []) if x.get("draft_fold_path") != str(du)]
        ds.insert(0, {"cloud_draft_cover": False, "cloud_draft_sync": False, "draft_cloud_last_action_download": False, "draft_cloud_purchase_info": "", "draft_cloud_template_id": "",
                      "draft_cloud_tutorial_info": "", "draft_cloud_videocut_purchase_info": "", "draft_cover": str(bia) if bia.is_file() else "", "draft_fold_path": str(du),
                      "draft_id": draft_id, "draft_is_ai_shorts": False, "draft_is_cloud_temp_draft": False, "draft_is_infinite_canvas_draft": False, "draft_is_invisible": False,
                      "draft_is_pippit_draft": False, "draft_is_web_article_video": False, "draft_json_file": str(du / "draft_info.json"), "draft_name": ten, "draft_new_version": "",
                      "draft_root_path": str(goc), "draft_timeline_materials_size": sum(Path(m["file_Path"]).stat().st_size for m in vat if Path(m["file_Path"]).is_file()),
                      "draft_type": "", "draft_web_article_video_enter_from": "", "pippit_avatar_url": "", "pippit_extra_info": "", "pippit_id": "", "pippit_user_name": "",
                      "streaming_edit_draft_ready": True, "tm_draft_cloud_completed": "", "tm_draft_cloud_entry_id": -1, "tm_draft_cloud_modified": 0, "tm_draft_cloud_parent_entry_id": -1,
                      "tm_draft_cloud_space_id": -1, "tm_draft_cloud_user_id": -1, "tm_draft_create": now_us, "tm_draft_modified": now_us, "tm_draft_removed": 0, "tm_duration": dai_us})
        rm["all_draft_store"] = ds
        shutil.copyfile(rp, rp.with_name("root_meta_info.json.k5bak"))
        tam = rp.with_name("root_meta_info.json.k5tam"); tam.write_text(json.dumps(rm, ensure_ascii=False), encoding="utf-8"); os.replace(tam, rp)


def kiem(thu_muc):
    """Soát dự án: đủ file, JSON đọc được, media và phông có thật. Trả danh sách lỗi (rỗng là đạt)."""
    du = Path(thu_muc); loi = []
    pj = nen.doc(du / "Timelines" / "project.json")
    if not pj: return ["thiếu Timelines/project.json"]
    for thu in [du] + [du / "Timelines" / t["id"] for t in pj.get("timelines", [])]:
        for f in ("draft_info.json", "draft_info.json.bak", "template-2.tmp"):
            try: json.loads((thu / f).read_text(encoding="utf-8"))
            except Exception as e: loi.append(f"{thu.name}/{f}: {e}")
    try: json.loads((du / "draft_meta_info.json").read_text(encoding="utf-8"))
    except Exception as e: loi.append(f"draft_meta_info.json: {e}")
    d = nen.doc(du / "draft_info.json")
    for m in d.get("materials", {}).get("videos", []) + d.get("materials", {}).get("audios", []):
        if not Path(m.get("path", "")).is_file(): loi.append("thiếu media: " + m.get("path", ""))
    for t in d.get("materials", {}).get("texts", []):
        ps = [t.get("font_path")] + [s.get("font", {}).get("path") for s in json.loads(t.get("content") or "{}").get("styles", [])]
        for p in ps:
            if not p or not Path(p).is_file(): loi.append(f"phông không có thật: {p!r}"); break
    loai = {tr["type"] for tr in d.get("tracks", [])}
    if "video" not in loai: loi.append("không có track video")
    return loi


def main(nguon=None, ten=None):
    if not nguon:
        ds = sorted((nen.lam_viec() / "Video_Xong").glob("*.mp4"), key=lambda f: f.stat().st_mtime)
        if not ds: print("Chưa có video nào trong Video_Xong. Dựng trước rồi chuyển sang CapCut."); return 1
        nguon = ds[-1]
    goc = tim_thu_muc()
    if not goc:
        print("Máy này chưa có CapCut (không thấy thư mục dự án). Cài CapCut bản máy tính, mở nó một lần, rồi chạy lại lệnh này."); return 1
    r = tao_du_an(nguon, ten, goc); loi = kiem(r["thu_muc"])
    print(f'CapCut: đã tạo dự án "{r["ten"]}" — mở CapCut là thấy\nThư mục: {r["thu_muc"]}')
    if loi: print("CẦN XEM: " + "; ".join(loi[:5])); return 1
    return 0
