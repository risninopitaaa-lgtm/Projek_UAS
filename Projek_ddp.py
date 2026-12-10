
"""Pengingat Waktu Kuliah - satu file.
Jalankan: streamlit run app.py
"""
import io
import json
import math
import struct
import time
import wave
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="Pengingat Waktu Kuliah", page_icon="⏰")

# ======================= DATA & FUNGSI BANTU =======================
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BASE_DIR = Path(__file__).parent
FILE_DATA = BASE_DIR / "data_kuliah.json"

# File audio alarm utama di folder yang sama dengan app.py
FILE_ALARM = BASE_DIR / "alarm_mp3.mpeg"

WIB = timezone(timedelta(hours=7))

MIME_BY_EXT = {
    ".mp3": "audio/mpeg",
    ".mpeg": "audio/mpeg",
    ".mp4": "audio/mp4",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
}


def sekarang():
    return datetime.now(WIB)


def muat_data():
    if FILE_DATA.exists():
        with open(FILE_DATA, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"jadwal": [], "tugas": []}


def simpan_data(data):
    with open(FILE_DATA, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def muat_ulang():
    if hasattr(st, "rerun"):
        st.rerun()
    else:
        st.experimental_rerun()


def ke_menit(jam):
    h, m = map(int, jam.split(":"))
    return h * 60 + m


def durasi_menit(mk):
    return ke_menit(mk["selesai"]) - ke_menit(mk["mulai"])


def waktu_mulai_berikutnya(mk, kini):
    selisih = (HARI.index(mk["hari"]) - kini.weekday()) % 7
    h, m = map(int, mk["mulai"].split(":"))
    waktu = (kini + timedelta(days=selisih)).replace(
        hour=h, minute=m, second=0, microsecond=0
    )
    if waktu <= kini:
        waktu += timedelta(days=7)
    return waktu


def kuliah_berikutnya(jadwal, kini, toleransi_menit=10):
    """Cari kuliah yang jadi target alarm.

    Kuliah yang baru mulai (dalam toleransi_menit terakhir) tetap jadi target,
    supaya alarm sempat bunyi tepat di jam mulainya. Kalau tidak ada,
    ambil kuliah terdekat yang akan datang.
    """
    kandidat = []
    for mk in jadwal:
        berikut = waktu_mulai_berikutnya(mk, kini)
        terakhir = berikut - timedelta(days=7)  # jam mulai terakhir yang sudah lewat
        if kini - terakhir <= timedelta(minutes=toleransi_menit):
            kandidat.append((terakhir, mk))
        else:
            kandidat.append((berikut, mk))
    if not kandidat:
        return None
    return min(kandidat, key=lambda x: x[0])


def format_sisa(selisih):
    total = int(selisih.total_seconds())
    if total <= 0:
        return "0 menit (waktu habis)"
    hari, sisa = divmod(total, 86400)
    jam, sisa = divmod(sisa, 3600)
    menit = sisa // 60
    bagian = []
    if hari > 0:
        bagian.append(f"{hari} hari")
    if jam > 0:
        bagian.append(f"{jam} jam")
    bagian.append(f"{menit} menit")
    return " ".join(bagian)


def buat_bunyi():
    """Cadangan bunyi bip 3 kali jika file audio belum tersedia."""
    laju = 44100
    hasil = io.BytesIO()
    with wave.open(hasil, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(laju)
        for _ in range(3):
            for i in range(int(laju * 0.25)):
                nilai = int(12000 * math.sin(2 * math.pi * 880 * i / laju))
                w.writeframes(struct.pack("<h", nilai))
            for i in range(int(laju * 0.15)):
                w.writeframes(struct.pack("<h", 0))
    return hasil.getvalue()


def ambil_audio_alarm():
    if FILE_ALARM.exists():
        ekstensi = FILE_ALARM.suffix.lower()
        mime = MIME_BY_EXT.get(ekstensi, "audio/mpeg")
        return FILE_ALARM.read_bytes(), mime, None
    return (
        buat_bunyi(),
        "audio/wav",
        f"File `{FILE_ALARM.name}` belum ada di folder — memakai bunyi bip cadangan.",
    )


def _mainkan_audio(data_audio, mime_type, autoplay=True):
    try:
        st.audio(data_audio, format=mime_type, autoplay=autoplay)
    except TypeError:
        st.audio(data_audio, format=mime_type)
        st.caption("Streamlit kamu versi lama: tekan tombol play di atas untuk bunyi.")


def putar_alarm(sumber_audio=None, tipe_mime=None, autoplay=True):
    """Putar file audio dari FILE_ALARM atau file yang diunggah."""
    if sumber_audio is not None:
        _mainkan_audio(sumber_audio, tipe_mime or "audio/mpeg", autoplay=autoplay)
        return

    data_audio, mime, catatan = ambil_audio_alarm()
    if catatan:
        st.caption(catatan)
    _mainkan_audio(data_audio, mime, autoplay=autoplay)


# ======================= MODUL 1: JADWAL KULIAH =======================
def modul_jadwal(data, key_prefix="utama"):
    st.header("📚 Jadwal Kuliah")
    st.write("Masukkan mata kuliah yang kamu ambil.")

    with st.form(f"form_jadwal_{key_prefix}", clear_on_submit=True):
        nama = st.text_input("Nama mata kuliah")
        hari = st.selectbox("Hari", HARI)
        kol1, kol2 = st.columns(2)
        mulai = kol1.time_input("Jam mulai")
        selesai = kol2.time_input("Jam selesai")
        ruang = st.text_input("Ruang / link kelas")
        kirim = st.form_submit_button("Tambah")

    if kirim:
        mulai_s = mulai.strftime("%H:%M")
        selesai_s = selesai.strftime("%H:%M")
        if nama.strip() == "":
            st.error("Nama mata kuliah tidak boleh kosong.")
        elif ke_menit(selesai_s) <= ke_menit(mulai_s):
            st.error("Jam selesai harus lebih besar dari jam mulai.")
        else:
            data["jadwal"].append(
                {
                    "nama": nama.strip(),
                    "hari": hari,
                    "mulai": mulai_s,
                    "selesai": selesai_s,
                    "ruang": ruang.strip(),
                }
            )
            simpan_data(data)
            st.success(f"{nama} berhasil ditambahkan.")
            muat_ulang()

    st.subheader("Daftar jadwal")
    if len(data["jadwal"]) == 0:
        st.info("Belum ada jadwal.")
    for i, mk in enumerate(data["jadwal"]):
        kol1, kol2 = st.columns([5, 1])
        kol1.write(f"**{mk['nama']}** — {mk['hari']}, {mk['mulai']}–{mk['selesai']} {mk['ruang']}")
        if kol2.button("Hapus", key=f"hapus_jadwal_{key_prefix}_{i}"):
            data["jadwal"].pop(i)
            simpan_data(data)
            muat_ulang()


# ======================= MODUL 2: JADWAL HARI INI =======================
def status_kuliah(mk, menit_kini):
    if menit_kini < ke_menit(mk["mulai"]):
        return "⏳ Belum mulai"
    elif menit_kini <= ke_menit(mk["selesai"]):
        return "🟢 Sedang berlangsung"
    else:
        return "✅ Selesai"


def modul_hari_ini(data):
    kini = sekarang()
    hari_ini = HARI[kini.weekday()]
    st.header(f"📅 Hari Ini: {hari_ini}")
    st.caption(kini.strftime("%d-%m-%Y %H:%M WIB"))

    menit_kini = kini.hour * 60 + kini.minute
    daftar = [mk for mk in data["jadwal"] if mk["hari"] == hari_ini]
    daftar.sort(key=lambda mk: ke_menit(mk["mulai"]))

    if len(daftar) == 0:
        st.success("Tidak ada kuliah hari ini. Selamat istirahat!")
        return

    for mk in daftar:
        st.markdown(
            f"**{mk['nama']}**  \n{mk['mulai']}–{mk['selesai']} {mk['ruang']}  \n"
            f"{status_kuliah(mk, menit_kini)}"
        )
        st.markdown("---")


# ======================= MODUL 3: PENGINGAT KULIAH =======================
def _render_panel_alarm(data, pantau, batas):
    kini = sekarang()

    terdekat = kuliah_berikutnya(data["jadwal"], kini)
    if terdekat is None:
        st.info("Isi jadwal dulu di modul Jadwal Kuliah.")
        return
    waktu, mk = terdekat
    id_target = f"auto|{mk['nama']}|{waktu.isoformat()}"

    sisa = waktu - kini
    menit_sisa = sisa.total_seconds() / 60

    st.subheader(mk["nama"])
    info_ruang = f" • Ruang/Link: {mk['ruang']}" if mk.get("ruang") else ""
    st.write(f"**{mk['hari']}**, {waktu.strftime('%d-%m-%Y %H:%M WIB')}{info_ruang}")
    st.metric("Mulai dalam", format_sisa(sisa))

    if "alarm_terpicu" not in st.session_state:
        st.session_state.alarm_terpicu = None
    if "alarm_dimatikan" not in st.session_state:
        st.session_state.alarm_dimatikan = None

    # Bunyi alarm otomatis tepat saat jam mulai tiba (menit_sisa <= 0)
    if menit_sisa <= 0:
        st.error(f"🔴 WAKTU HABIS! {mk['nama']} sudah dimulai!")
        if st.session_state.alarm_dimatikan == id_target:
            st.caption("Alarm untuk kuliah ini sudah dimatikan.")
        else:
            baru_terpicu = st.session_state.alarm_terpicu != id_target
            if baru_terpicu:
                st.session_state.alarm_terpicu = id_target
            putar_alarm(autoplay=baru_terpicu)
            if baru_terpicu:
                st.caption("Jika suara belum terdengar otomatis karena kebijakan browser, tekan tombol Play pada pemutar di atas.")
            if st.button("🔕 Matikan Alarm", key="reset_alarm"):
                st.session_state.alarm_dimatikan = id_target
                muat_ulang()
    elif menit_sisa <= batas:
        st.warning(f"⚠️ Segera bersiap! {mk['nama']} mulai dalam {int(menit_sisa)} menit lagi.")
    elif menit_sisa <= 24 * 60:
        st.info("Kuliah ini mulai hari ini/besok. Siapkan materinya.")
    else:
        st.success("Masih lama, santai dulu.")

    if not hasattr(st, "fragment") and pantau and menit_sisa > 0:
        time.sleep(5)
        st.rerun()


def modul_pengingat(data):
    st.header("⏰ Pengingat Kuliah Berikutnya")

    if len(data["jadwal"]) == 0:
        st.info("Isi jadwal dulu di modul Jadwal Kuliah.")
        return

    batas = st.slider("Tampilkan peringatan persiapan jika kurang dari (menit)", 5, 120, 30)
    pantau = st.checkbox("Aktifkan pantauan otomatis (tiap 5 detik)", value=True)

    if st.button("Perbarui waktu sekarang"):
        muat_ulang()

    if hasattr(st, "fragment"):
        interval = 5 if pantau else None

        @st.fragment(run_every=interval)
        def _frag_alarm():
            _render_panel_alarm(data, pantau, batas)

        _frag_alarm()
    else:
        _render_panel_alarm(data, pantau, batas)

    st.markdown("---")
    st.write("Tes suara alarm (untuk demo):")
    if st.button("🔔 Tes alarm"):
        putar_alarm(autoplay=True)


# ======================= MODUL 4: TUGAS & DEADLINE =======================
def modul_tugas(data):
    st.header("📝 Tugas & Deadline")

    with st.form("form_tugas", clear_on_submit=True):
        judul = st.text_input("Judul tugas")
        mk = st.text_input("Mata kuliah")
        tenggat = st.date_input("Deadline", value=date.today())
        kirim = st.form_submit_button("Tambah tugas")

    if kirim:
        if judul.strip() == "":
            st.error("Judul tugas tidak boleh kosong.")
        else:
            data["tugas"].append(
                {"judul": judul.strip(), "mk": mk.strip(),
                 "deadline": tenggat.isoformat(), "selesai": False}
            )
            simpan_data(data)
            st.success("Tugas ditambahkan.")

    hari_ini = sekarang().date()
    belum_selesai = [(i, t) for i, t in enumerate(data["tugas"]) if not t["selesai"]]
    urut = sorted(belum_selesai, key=lambda x: x[1]["deadline"])

    if len(urut) == 0:
        st.info("Belum ada tugas.")
    for i, t in urut:
        sisa = (date.fromisoformat(t["deadline"]) - hari_ini).days
        kol1, kol2 = st.columns([4, 1])
        kol1.write(f"**{t['judul']}** ({t['mk']})  \n{t['deadline']} — sisa {sisa} hari")
        if kol2.checkbox("Selesai", key=f"selesai_{i}"):
            data["tugas"][i]["selesai"] = True
            simpan_data(data)
            muat_ulang()


# ======================= MODUL 5: RINGKASAN =======================
def modul_statistik(data):
    st.header("📊 Rangkuman")

    if len(data["jadwal"]) == 0:
        st.info("Yaah belum ada jadwal.")
        return

    jam_per_hari = {}
    for hari in HARI:
        total = 0
        for mk in data["jadwal"]:
            if mk["hari"] == hari:
                total += durasi_menit(mk)
        jam_per_hari[hari] = round(total / 60, 1)

    total_jam = sum(jam_per_hari.values())
    hari_terpadat = max(jam_per_hari, key=jam_per_hari.get)

    kol1, kol2, kol3 = st.columns(3)
    kol1.metric("Mata kuliah", len(data["jadwal"]))
    kol2.metric("Total jam/minggu", total_jam)
    kol3.metric("Hari terpadat", hari_terpadat)

    st.subheader("Jam kuliah per hari")
    st.bar_chart(jam_per_hari)

    belum = len([t for t in data["tugas"] if not t["selesai"]])
    selesai = len(data["tugas"]) - belum
    st.write(f"Tugas belum selesai: **{belum}** | selesai: **{selesai}**")


MENU = {
    "1. Jadwal Kuliah": modul_jadwal,
    "2. Jadwal Hari Ini": modul_hari_ini,
    "3. Pengingat Kuliah": modul_pengingat,
    "4. Tugas & Deadline": modul_tugas,
    "5. Rangkuman": modul_statistik,
}

if "data" not in st.session_state:
    st.session_state["data"] = muat_data()

st.sidebar.title("⏰ Pengingat Waktu Kuliah")
pilihan = st.sidebar.radio("Menu", list(MENU.keys()), key="menu_utama")

MENU[pilihan](st.session_state["data"])