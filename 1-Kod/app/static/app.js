/* EXT4 Explorer - istemci tarafi. Butun veriler sunucudaki gercek komut ciktilarindan ve results/ CSV dosyalarindan gelir. */
"use strict";
const $ = s => document.querySelector(s);
const e = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const sayi = (x, k = 0) => (x === null || x === undefined || x === "" || isNaN(x)) ? "–" : Number(x).toLocaleString("tr-TR", {maximumFractionDigits: k});
const SEKMELER = [["dashboard","Dashboard"],["inode","Inode Analyzer"],["extent","Extent Visualizer"],["journal","Journal Analyzer"],["perf","Performance Tests"],["rapor","Reports"]];
let AKTIF = "dashboard", DURUM = {}, SON_KOMUT = 0, S = null;

/* ---------------- yardimcilar ---------------- */
function bildir(m, hata) { const b = $("#bildirim"); b.textContent = m; b.className = "bildirim" + (hata ? " hata" : ""); clearTimeout(bildir.t); bildir.t = setTimeout(() => b.classList.add("gizli"), hata ? 9000 : 3500); }
async function api(yol, govde) {
  const r = await fetch(yol, govde ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(govde)} : {});
  let j; try { j = await r.json(); } catch { throw new Error("Sunucudan geçersiz yanıt (" + r.status + ")"); }
  if (!r.ok || j.hata) throw new Error(j.hata || ("HTTP " + r.status));
  return j;
}
async function sonuclariYukle() { S = await api("/api/sonuclar"); return S; }
function tablo(satirlar, alanlar, basliklar, vurgu) {
  if (!satirlar || !satirlar.length) return `<div class="bos">Bu deney henüz çalıştırılmadı; gösterilecek gerçek veri yok.</div>`;
  alanlar = alanlar || Object.keys(satirlar[0]);
  return `<div class="tablo-kap"><table><tr>${alanlar.map((a, i) => `<th>${e((basliklar || [])[i] || a)}</th>`).join("")}</tr>${satirlar.map(r =>
    `<tr class="${vurgu && vurgu(r) ? "vurgu" : ""}">${alanlar.map(a => `<td>${e(r[a])}</td>`).join("")}</tr>`).join("")}</table></div>`;
}
const grafik = ad => S && S.grafikler.includes(ad) ? `<div class="grafik"><img src="/dosya/evidence/grafikler/${ad}?t=${Date.now()}" alt="${e(ad)}"></div>` : "";
const kaynak = t => `<div class="gercek">● Gerçek veri · ${e(t)}</div>`;
function deneyButonu(no, yazi, sure) {
  const kilit = !DURUM.kok ? `disabled title="Deney başlatmak için uygulamayı sudo ile açın"` : "";
  return `<button class="btn yesil" ${kilit} onclick="deneyBaslat('${no}', this)">▶ ${e(yazi)}</button><span class="yuk">${!DURUM.kok ? "root yok: yalnızca kayıtlı sonuçlar" : e(sure)}</span>`;
}
async function deneyBaslat(no, btn) {
  const tekrar = parseInt(($("#tekrar") || {}).value || "5", 10);
  btn.disabled = true; const eski = btn.textContent; btn.textContent = "Çalışıyor…";
  try {
    const j = await api("/api/deney", {no, tekrar});
    bildir(`Deney ${no} tamamlandı (${j.sure_sn} sn). Sonuçlar results/ klasörüne kaydedildi.`);
    await sonuclariYukle(); await durumYenile(); git(AKTIF);
  } catch (x) { bildir("Deney çalıştırılamadı:\n" + x.message, true); }
  finally { btn.disabled = false; btn.textContent = eski; }
}

/* ---------------- komut paneli ve durum ---------------- */
async function durumYenile() {
  try {
    DURUM = await api("/api/durum");
    $("#d-kok").textContent = DURUM.kok ? "root: evet" : "root yok (salt okuma)"; $("#d-kok").className = "rozet " + (DURUM.kok ? "iyi" : "uyari");
    $("#d-disk").textContent = DURUM.bagli ? "deney diski bağlı" : "disk bağlı değil"; $("#d-disk").className = "rozet " + (DURUM.bagli ? "iyi" : "");
    const c = $("#calisan");
    if (DURUM.calisan) { c.classList.remove("gizli"); c.textContent = `⏳ ${DURUM.calisan} çalışıyor… ${DURUM.sure} sn`; } else c.classList.add("gizli");
  } catch {}
}
async function komutlariYenile() {
  try {
    const j = await api("/api/komutlar?son=" + SON_KOMUT);
    if (j.toplam < SON_KOMUT) SON_KOMUT = 0;
    j.komutlar.forEach(k => {
      const d = document.createElement("div"); d.className = "km" + (k.kod ? " hatali" : "");
      d.innerHTML = `<div class="z">${e(k.zaman)} · çıkış kodu ${e(k.kod)}</div><div class="c">${e(k.komut)}</div>${k.cikti ? `<pre>${e(k.cikti)}</pre>` : ""}`;
      $("#komutlar").prepend(d);
    });
    SON_KOMUT = j.toplam;
    while ($("#komutlar").children.length > 200) $("#komutlar").lastChild.remove();
  } catch {}
}
$("#panel-kapa").onclick = () => { document.querySelector(".duzen").classList.add("panelsiz"); $("#panel").classList.add("gizli"); $("#panel-ac").classList.remove("gizli"); };
$("#panel-ac").onclick = () => { document.querySelector(".duzen").classList.remove("panelsiz"); $("#panel").classList.remove("gizli"); $("#panel-ac").classList.add("gizli"); };

/* ---------------- sekmeler ---------------- */
function sekmeler() { $("#sekmeler").innerHTML = SEKMELER.map(([k, a]) => `<button class="${k === AKTIF ? "aktif" : ""}" onclick="git('${k}')">${a}</button>`).join(""); }
async function git(k) {
  AKTIF = k; sekmeler(); $("#ana").innerHTML = `<p class="yuk">Yükleniyor…</p>`;
  try { if (!S) await sonuclariYukle(); await SAYFA[k](); } catch (x) { $("#ana").innerHTML = `<div class="bos kotu">Hata: ${e(x.message)}</div>`; }
  $("#ana").scrollTop = 0;
}

const SAYFA = {};

/* ---------- 1. Dashboard ---------- */
SAYFA.dashboard = async () => {
  let d = null, hata = "";
  try { d = await api("/api/dashboard"); } catch (x) { hata = x.message; }
  const o = S.ozet, p = Object.fromEntries((S.performans_ozet || []).map(r => [r.test, r]));
  const kat = p.okuma_30MB_parcali && p.okuma_30MB_bitisik ? (p.okuma_30MB_parcali.ortalama / p.okuma_30MB_bitisik.ortalama) : null;
  const ex = o[2] && o[2].extent_parcali ? o[2].extent_parcali.ortalama : null;
  const ks = o[5] && o[5].elektrik_kesintisi;
  $("#ana").innerHTML = `<h2>Dashboard</h2>
  <p class="ac">EXT4 dosya sisteminin genel durumu. Bütün değerler deney diski üzerinde <code>dumpe2fs</code> çalıştırılarak alınır; gerçek diske dokunulmaz.</p>
  <div class="teori"><b class="e">Teori · EXT4 mimarisi</b><br>Disk, eşit büyüklükte <b>blok gruplarına</b> bölünür. Her grupta süper blok yedeği, grup tanımlayıcıları, blok ve inode <b>bitmap</b>'leri ile <b>inode tablosu</b> bulunur; geri kalan alan <b>veri bloklarıdır</b>. Dosyanın adı dizin girdisinde, meta verisi <b>inode</b>'da, verinin yeri <b>extent</b> ağacında tutulur. Değişiklikler önce <b>journal</b>'a (jbd2) yazılır.</div>
  <div class="satir">${DURUM.kok ? `<button class="btn" onclick="diskOlustur(this)">Yeni deney diski oluştur (200 MB)</button>` : ""}${kaynak(d ? (d.kaynak === "canli" ? "canlı · " + d.imaj : "kayıtlı · son deney diski") : "yok")}</div>
  ${d ? `<div class="kartlar">
    <div class="kart"><b>${sayi(d.imaj_boyutu_mb)} MB</b><span>Disk görüntüsü (${e(d.imaj)})</span></div>
    <div class="kart"><b>${sayi(d.blok_boyutu)} B</b><span>Blok boyutu</span></div>
    <div class="kart"><b>${sayi(d.blok_sayisi)}</b><span>Toplam blok</span><small>boş ${sayi(d.bos_blok)} · kullanılan ${sayi(d.kullanilan_blok)}</small><div class="bar"><i style="width:${100 * d.kullanilan_blok / d.blok_sayisi}%"></i></div></div>
    <div class="kart"><b>${sayi(d.inode_sayisi)}</b><span>Toplam inode (${e(d.inode_boyutu)} B)</span><small>boş ${sayi(d.bos_inode)} · kullanılan ${sayi(d.kullanilan_inode)}</small><div class="bar"><i style="width:${100 * d.kullanilan_inode / d.inode_sayisi}%"></i></div></div>
    <div class="kart"><b>${e(d.journal_boyutu || "yok")}</b><span>Journal · inode ${e(d.journal_inode)}</span><small>${e(d.journal_ozellikleri)}</small></div>
    <div class="kart"><b>${sayi((d.gruplar || []).length)}</b><span>Blok grubu</span><small>${sayi(d.grup_basina_blok)} blok/grup</small></div></div>
    <h3>Dosya sistemi özellikleri</h3><p>${(d.ozellikler || "").split(" ").map(f => `<code>${e(f)}</code>`).join(" ")}</p>
    <p class="yuk">Durum: ${e(d.durum)} · UUID ${e(d.uuid)}${d.baglama ? " · bağlama: " + e(d.baglama) : ""}</p>
    ${tablo(d.gruplar, ["no", "baslangic", "bitis", "bayraklar"], ["Grup", "İlk blok", "Son blok", "Bayraklar"])}` : `<div class="bos">${e(hata)}</div>`}
  <h3>Deneylerin özeti</h3>${kaynak("results/ · son ölçüm " + S.guncelleme)}
  <div class="buyuk">
    <div class="bk" style="background:#E63946"><b>${ex !== null ? "1 → " + sayi(ex) : "–"}</b><span>extent: 30 MB dosya bitişik diskte tek parça, parçalı diskte (Deney 2)</span></div>
    <div class="bk" style="background:#1D70F5"><b>${kat ? sayi(kat, 1) + " kat" : "–"}</b><span>parçalı dosyanın soğuk okuması daha yavaş (Deney 2, n=5)</span></div>
    <div class="bk" style="background:#2A9D8F"><b>${ks ? ks.tutarli + " / " + ks.tekrar : "–"}</b><span>elektrik kesintisinden sonra journal ile tutarlı hale gelen disk (Deney 5)</span></div></div>
  <div class="kartlar">${["inode_results.csv", "extent_results.csv", "journal_results.csv", "performance_results.csv", "error_tests.csv"].map(f =>
    `<div class="kart"><b style="font-size:15px">${S.csvler.includes(f) ? "✓ " : "✗ "}${e(f)}</b><span>${S.csvler.includes(f) ? "kaydedildi" : "henüz çalıştırılmadı"}</span></div>`).join("")}</div>`;
};
async function diskOlustur(btn) {
  btn.disabled = true;
  try { await api("/api/disk", {}); bildir("Yeni 200 MB'lık ext4 deney diski oluşturuldu ve bağlandı."); await durumYenile(); git(AKTIF); }
  catch (x) { bildir(x.message, true); } finally { btn.disabled = false; }
}

/* ---------- 2. Inode Analyzer ---------- */
SAYFA.inode = async () => {
  const f = await api("/api/dosyalar"), o = S.ozet[1];
  $("#ana").innerHTML = `<h2>Inode Analyzer</h2>
  <p class="ac">Bir dosya seç; uygulama <code>stat</code> ve <code>debugfs stat</code> komutlarını gerçek deney diskinde çalıştırır ve inode numarasını dosyanın meta verisiyle ilişkilendirir.</p>
  <div class="teori"><b class="e">Teori · Inode</b><br>Inode, bir dosyanın kimlik kartıdır: tür, izinler, sahip (uid/gid), boyut, link sayısı, zaman damgaları ve verinin hangi bloklarda olduğu (extent'ler). <b>Dosyanın adı inode'da değil, dizin girdisinde</b> tutulur; bu yüzden aynı inode'un birden fazla adı (hard link) olabilir. Ext4'te inode boyutu varsayılan 256 bayttır; 1–10 arası inode'lar ayrılmıştır (2 = kök dizin, 8 = journal).</div>
  <h3>Canlı inceleme</h3>
  ${f.bagli ? `<div class="satir"><select id="dsec">${f.dosyalar.map(x => `<option value="${e(x.yol)}">${e(x.yol)} (${sayi(x.boyut)} B)${x.link ? " →link" : ""}</option>`).join("") || "<option value=''>(disk boş)</option>"}</select>
     <button class="btn" onclick="inodeGoster($('#dsec').value)">İncele</button></div>
     <div class="satir"><input id="yad" value="notum.txt" size="14" placeholder="dosya adı"><input id="yicerik" value="Merhaba hocam" size="26" placeholder="içerik"><input id="yboyut" type="number" min="0" max="51200" value="0" style="width:90px" title="0 ise içerik yazılır; değilse bu kadar KB">KB
     <button class="btn ik" onclick="dosyaOlustur()">Dosya oluştur ve incele</button></div>`
    : `<div class="bos">Deney diski bağlı değil. ${DURUM.kok ? "Dashboard'dan yeni deney diski oluşturun." : "Uygulamayı sudo ile açın."} Aşağıda Deney 1'in kayıtlı gerçek sonuçları var.</div>`}
  <div id="inode-sonuc"></div>
  <h3>Deney 1 · Inode analizi</h3>
  <div class="satir">${deneyButonu("1", "Deney 1'i çalıştır", "~5 sn")}</div>
  ${o ? `${kaynak("results/inode_results.csv")}
   <div class="zincir">${halkalar(o.yol.dosya, o.yol.inode, "(0):" + o.yol.blok, o.yol.blok)}</div>
   <div class="terminal" style="color:#7CFC9A">${e(o.yol.okunan)}</div>
   <p class="yuk">↑ Blok ${e(o.yol.blok)} dosya adı kullanılmadan imajdan okundu: ${o.yol.dogrulandi ? "<span class='iyi'>içerik dosyayla aynı</span>" : "<span class='kotu'>farklı</span>"}.
   Asıl ad silinince hard link: "${e(o.hard_link_okundu)}"; soft link: ${e(o.soft_link)}. Silinen inode numarası yeni dosyaya ${e(o.inode_tekrar_kullanimi)} kez tekrar verildi.</p>` : ""}
  ${tablo(S.inode, ["deney", "tekrar", "dosya", "inode", "tur", "boyut_bayt", "izinler", "uid", "link_sayisi", "blok_512", "extent_sayisi", "ilk_fiziksel_blok", "not"],
          ["Deney", "#", "Dosya", "Inode", "Tür", "Boyut (B)", "İzin", "UID", "Link", "Blok (512 B)", "Extent", "İlk blok", "Not"], r => r.deney === "link")}`;
};
function halkalar(ad, ino, ext, blok) {
  return [["İsim", ad, "dizin girdisi", "#6C7A91"], ["Inode", ino, "kimlik kartı", "#E63946"], ["Extent", ext, "mantıksal:fiziksel", "#F4A261"], ["Blok", blok, "4 KB veri", "#2A9D8F"]]
    .map(([a, v, s, r], i) => `${i ? '<div class="ok">→</div>' : ""}<div class="halka" style="background:${r}"><small>${a}</small><b>${e(v)}</b><small>${s}</small></div>`).join("");
}
async function inodeGoster(yol) {
  if (!yol) return;
  try {
    const b = await api("/api/inode?yol=" + encodeURIComponent(yol)), x = b.debugfs.extents;
    $("#inode-sonuc").innerHTML = `${kaynak("stat + debugfs · " + b.yol)}
    <div class="zincir">${halkalar(b.yol, b.inode, x.length ? `(${x[0].mantiksal}):${x[0].fiziksel}` : (b.debugfs.fast_link ? "fast link" : "yok"), x.length ? x[0].fiziksel : "–")}</div>
    <div class="kartlar">${[["Inode", b.inode], ["Tür", b.tur], ["İzinler", b.izinler], ["Sahip uid/gid", b.uid + "/" + b.gid], ["Boyut", sayi(b.boyut) + " B"], ["Link sayısı", b.link_sayisi],
      ["Blok (512 B)", b.blok_512], ["Extent sayısı", x.length], ["Flags", b.debugfs.flags]].map(([a, v]) => `<div class="kart"><b style="font-size:17px">${e(v)}</b><span>${a}</span></div>`).join("")}</div>
    <p>atime ${e(b.atime)} · mtime ${e(b.mtime)} · ctime ${e(b.ctime)}${b.debugfs.fast_link ? ` · <b>fast symlink</b> → ${e(b.debugfs.fast_link)}` : ""}</p>
    <div class="iki"><div><b>debugfs stat &lt;${e(b.inode)}&gt;</b><div class="terminal">${e(b.debugfs_cikti)}</div></div><div><b>stat</b><div class="terminal">${e(b.stat_cikti)}</div></div></div>`;
  } catch (x) { bildir(x.message, true); }
}
async function dosyaOlustur() {
  try {
    const b = await api("/api/dosya", {ad: $("#yad").value, icerik: $("#yicerik").value, boyut_kb: parseInt($("#yboyut").value || "0", 10)});
    bildir(`${b.yol} oluşturuldu (inode ${b.inode}).`); await SAYFA.inode(); inodeGoster(b.yol);
  } catch (x) { bildir(x.message, true); }
}

/* ---------- 3. Extent Visualizer ---------- */
SAYFA.extent = async () => {
  const f = await api("/api/dosyalar"), o = S.ozet[2];
  $("#ana").innerHTML = `<h2>Extent Visualizer</h2>
  <p class="ac">Dosyanın verisinin diskte nasıl dağıldığı <code>filefrag -v</code> (FIEMAP ioctl) ile alınır: her extent için mantıksal başlangıç, fiziksel başlangıç ve uzunluk.</p>
  <div class="teori"><b class="e">Teori · Extent</b><br>Extent, "mantıksal blok <i>L</i>'den başlayarak <i>N</i> blok, fiziksel blok <i>P</i>'den itibaren" diyen tek bir kayıttır (en çok 32 768 blok = 128 MB). Inode'un içinde 4 extent'e yer vardır; fazlası için extent ağacı derinleşir. Ardışık boş alan yoksa çok bloklu ayırıcı (mballoc) dosyayı parçalara böler: <b>extent sayısı = parçalanma ölçüsü</b>.</div>
  <h3>Canlı inceleme</h3>
  ${f.bagli ? `<div class="satir"><select id="esec">${f.dosyalar.filter(x => !x.link).map(x => `<option value="${e(x.yol)}">${e(x.yol)} (${sayi(x.boyut)} B)</option>`).join("") || "<option value=''>(disk boş)</option>"}</select>
     <button class="btn" onclick="extentGoster($('#esec').value)">Extent'leri göster</button></div>` : `<div class="bos">Deney diski bağlı değil; aşağıda Deney 2'nin kayıtlı sonuçları var.</div>`}
  <div id="extent-sonuc"></div>
  <h3>Deney 2 · Bitişik ve parçalı yerleşim</h3>
  <div class="satir">${deneyButonu("2", "Deney 2'yi çalıştır", "~1 dk")}</div>
  ${o ? `${kaynak("results/extent_summary.csv, extent_results.csv")}
   <p>Parçalı disk: önce ${sayi(o.delikli_disk.dosya_sayisi)} adet 64 KB dosyayla %${e(o.delikli_disk.dolu_yuzde)} dolduruldu, tek numaralılar silinerek %${e(o.delikli_disk.delikli_yuzde)}'ye indirildi; boş alan 64 KB'lık deliklerden oluştu.</p>` : ""}
  ${tablo(S.extent_ozet, ["senaryo", "dosya", "boyut_bayt", "extent_sayisi", "teorik_64KB", "ilk_fiziksel_blok"], ["Senaryo", "Dosya", "Boyut (B)", "Extent", "Teorik (boyut/64 KB)", "İlk fiziksel blok"], r => r.senaryo === "parcali")}
  <div class="iki">${grafik("extent_sayisi.svg")}${grafik("extent_okuma.svg")}</div>
  ${o ? `<p>30 MB dosya: bitişik diskte <b>${sayi(o.extent_bitisik.ortalama, 1)}</b> extent, okuma <b>${sayi(o.okuma_bitisik_ms.ortalama, 1)} ± ${sayi(o.okuma_bitisik_ms.std_sapma, 1)} ms</b>; parçalı diskte <b>${sayi(o.extent_parcali.ortalama, 1)}</b> extent, okuma <b>${sayi(o.okuma_parcali_ms.ortalama, 1)} ± ${sayi(o.okuma_parcali_ms.std_sapma, 1)} ms</b> (n=${o.okuma_parcali_ms.n}).</p>` : ""}
  <h3>Parçalanma haritası</h3>${grafik("parcalanma_haritasi.svg") || `<div class="bos">Harita henüz yok.</div>`}`;
};
async function extentGoster(yol) {
  if (!yol) return;
  try {
    const r = await api("/api/extent?yol=" + encodeURIComponent(yol)), T = r.toplam_blok || 1;
    $("#extent-sonuc").innerHTML = `${kaynak("filefrag -v · " + r.yol)}
    <p><b>${sayi(r.extent_sayisi)}</b> extent · ${sayi(r.boyut)} bayt · ${r.extent_sayisi <= 1 ? "<span class='iyi'>bitişik</span>" : "<span class='kotu'>parçalı</span>"}</p>
    <div class="yerlesim" title="Diskin tamamı (0 – ${T} blok)">${r.extents.map(x => `<i style="left:${100 * x.fiziksel_baslangic / T}%;width:${Math.max(100 * x.uzunluk_blok / T, 0.15)}%"></i>`).join("")}</div>
    <p class="yuk">Çubuk diskin tamamını (0 – ${sayi(T)} blok) gösterir; kırmızı alanlar bu dosyanın blokları.</p>
    ${tablo(r.extents.slice(0, 300), ["no", "mantiksal_baslangic", "mantiksal_bitis", "fiziksel_baslangic", "fiziksel_bitis", "uzunluk_blok"], ["#", "Mantıksal başl.", "Mantıksal son", "Fiziksel başl.", "Fiziksel son", "Uzunluk (blok)"])}
    <details><summary>Ham filefrag çıktısı</summary><div class="terminal">${e(r.cikti)}</div></details>`;
  } catch (x) { bildir(x.message, true); }
}

/* ---------- 4. Journal Analyzer ---------- */
SAYFA.journal = async () => {
  const j = S.journal_yapilandirma, o = S.ozet[3], h = S.ozet[5];
  const modlar = o ? Object.entries(o.modlar).map(([m, v]) => ({mod: m, kucuk: `${sayi(v.kucuk.ortalama, 1)} ± ${sayi(v.kucuk.std_sapma, 1)}`, kmin: sayi(v.kucuk.min, 1), kmax: sayi(v.kucuk.max, 1),
    buyuk: `${sayi(v.buyuk.ortalama, 1)} ± ${sayi(v.buyuk.std_sapma, 1)}`, bmin: sayi(v.buyuk.min, 1), bmax: sayi(v.buyuk.max, 1)})) : [];
  $("#ana").innerHTML = `<h2>Journal Analyzer</h2>
  <p class="ac">Journal yapılandırması <code>dumpe2fs</code>, <code>tune2fs -l</code> ve <code>debugfs</code> ile okunur; günlükleme modları ayrı deney disklerinde karşılaştırılır; kesinti sonrası kurtarma <code>e2fsck</code> ile denetlenir.</p>
  <div class="teori"><b class="e">Teori · Journal (jbd2)</b><br>Bir değişiklik önce journal'a bir <b>işlem</b> (transaction) olarak yazılır: bir <b>descriptor</b> bloğu (hangi bloklar değişecek), blokların kopyaları ve bir <b>commit</b> bloğu (işlem tamamlandı). Sonra bloklar asıl yerlerine işlenir (checkpoint). Sistem yarıda kesilirse, commit'i olan işlemler yeniden oynatılır (replay); commit'i olmayanlar atılır. Böylece dosya sistemi tutarlı kalır.<br>
  <b>Modlar:</b> <code>ordered</code> (varsayılan: yalnız meta veri journal'a, veri önce diske), <code>writeback</code> (yalnız meta veri, sıra garantisi yok), <code>journal</code> (veri de journal'a: en güvenli, en yavaş). <code>journal_yok</code>: <code>mkfs -O ^has_journal</code> ile journal'sız karşılaştırma.</div>
  <div class="satir">${deneyButonu("3", "Deney 3: journal modlarını karşılaştır", "~1–2 dk")}</div>
  ${j ? `${kaynak("evidence/deney3_journal_yapilandirma.json (dumpe2fs -h)")}
   <div class="kartlar">${["Total journal size", "Total journal blocks", "Journal inode", "Max transaction length", "Journal sequence", "Journal checksum type"].map(k => `<div class="kart"><b style="font-size:17px">${e(j[k] || "–")}</b><span>${k}</span></div>`).join("")}</div>
   <p>Journal özellikleri: <code>${e(j["Journal features"])}</code> · logdump'ta görülen tamamlanmış işlem (commit) sayısı: <b>${e(j.logdump_islem_sayisi)}</b></p>
   <b>debugfs logdump (ilk satırlar)</b><div class="terminal">${e((j.logdump_ornek || []).join("\n") || "logdump boş: tüm işlemler checkpoint edilmiş olabilir.")}</div>
   <p class="yuk">Not: logdump yalnızca journal'daki blok başlıklarını (descriptor/commit, sıra numarası) gösterir; işlem içerikleri burada çözümlenmez.</p>` : ""}
  <h3>Günlükleme modlarının karşılaştırması</h3>${o ? kaynak("results/journal_results.csv") : ""}
  ${tablo(modlar, ["mod", "kucuk", "kmin", "kmax", "buyuk", "bmin", "bmax"], ["Mod", "200×4 KB + fsync (ms) ort ± ss", "min", "maks", "20 MB + fsync (ms) ort ± ss", "min", "maks"])}
  <div class="iki">${grafik("journal_kucuk.svg")}${grafik("journal_buyuk.svg")}</div>
  <h3>Deney 5 · Hata ve dayanıklılık</h3>
  <div class="satir">${deneyButonu("5", "Deney 5'i çalıştır", "~30 sn")}</div>
  ${h ? `${kaynak("results/error_tests.csv")}<div class="uc">
     <div class="kart"><b>${h.elektrik_kesintisi.tutarli}/${h.elektrik_kesintisi.tekrar}</b><span>Elektrik kesintisi: needs_recovery ${h.elektrik_kesintisi.needs_recovery}/${h.elektrik_kesintisi.tekrar}, "recovering journal" ${h.elektrik_kesintisi.recovering_journal}/${h.elektrik_kesintisi.tekrar}, ikinci e2fsck temiz</span></div>
     <div class="kart"><b>${h.surec_olduruldu_kill9.tutarli}/${h.surec_olduruldu_kill9.tekrar}</b><span>Yazan süreç kill -9 ile öldürüldü; dosya yarım kaldı, dosya sistemi tutarlı</span></div>
     <div class="kart"><b>${h.dolan_disk.tutarli}/${h.dolan_disk.tekrar}</b><span>Dolan disk: ENOSPC alındı, yer açılınca yazma çalıştı, e2fsck temiz</span></div></div>` : ""}
  ${tablo(S.hata_testleri)}`;
};

/* ---------- 5. Performance Tests ---------- */
SAYFA.perf = async () => {
  const strace = S.kanitlar.includes("strace_ozet.txt"), fio = S.kanitlar.includes("fio_ciktisi.txt");
  $("#ana").innerHTML = `<h2>Performance Tests</h2>
  <p class="ac">Her test yeni bir deney diskinde en az 5 kez tekrarlanır. Süreler Python <code>time.perf_counter()</code> ile ölçülür; okuma ve metadata testlerinden önce sayfa önbelleği <code>/proc/sys/vm/drop_caches</code> ile boşaltılır (soğuk ölçüm).</p>
  <div class="teori"><b class="e">Ölçülenler</b><br>
  <b>dosya_olusturma_500</b>: 500 boş dosya oluşturma + sync · <b>metadata_stat_500_soguk</b>: 500 dosyada <code>stat</code> · <b>yazma_30MB_fsync</b>: 30 MB yazma + fsync · <b>okuma_30MB_soguk</b>: 30 MB okuma · <b>fsync_gecikmesi_4KB</b>: 100 kez (4 KB yaz + fsync), fsync başına ortalama · <b>okuma_30MB_bitisik / parcali</b>: Deney 2'den, extent sayısı ile erişim süresi ilişkisi.</div>
  <div class="satir">Tekrar: <input id="tekrar" type="number" min="5" max="20" value="5" style="width:70px">${deneyButonu("4", "Deney 4'ü çalıştır", "~1 dk")}</div>
  ${S.performans_ozet.length ? kaynak("results/performance_summary.csv") : ""}
  ${tablo(S.performans_ozet, ["test", "n", "ortalama", "std_sapma", "min", "max", "birim"], ["Test", "n", "Ortalama", "Std. sapma", "Min", "Maks", "Birim"])}
  <div class="uc">${S.grafikler.filter(g => g.startsWith("perf_")).map(grafik).join("")}${grafik("extent_okuma.svg")}</div>
  <p class="yuk">strace: ${strace ? `<a href="/dosya/evidence/strace_ozet.txt" target="_blank">özet</a> · <a href="/dosya/evidence/strace_dosya_islemleri.txt" target="_blank">sistem çağrısı izi</a>` : "bu sistemde kurulu değil, iz alınamadı (evidence/strace_YOK.txt)"} ·
  fio: ${fio ? `<a href="/dosya/evidence/fio_ciktisi.txt" target="_blank">çıktı</a>` : "kurulu değil; ölçümler Python ile yapıldı (evidence/fio_YOK.txt)"}</p>
  <details><summary>Ham ölçümler (performance_results.csv)</summary>${tablo(S.performans, ["deney", "test", "tekrar", "deger", "birim", "ek"])}</details>`;
};

/* ---------- 6. Reports ---------- */
SAYFA.rapor = async () => {
  $("#ana").innerHTML = `<h2>Reports</h2>
  <p class="ac">Bütün sonuçlar gerçekten çalıştırılan komutlardan üretildi ve aşağıdaki dosyalarda saklanıyor. Son ölçüm: <b>${e(S.guncelleme)}</b>.</p>
  <div class="satir"><a class="btn" href="/api/rapor" target="_blank">HTML raporu görüntüle</a><a class="btn ik" href="/api/rapor?indir=1">HTML raporu indir</a>
  <span class="yuk">PDF için: raporu açıp tarayıcıda Yazdır → PDF olarak kaydet.</span></div>
  <h3>Ölçüm sonuçları (results/)</h3><div class="liste">${S.csvler.map(f => `<a href="/dosya/results/${e(f)}?indir=1">⬇ ${e(f)}</a>`).join("") || "<span class='bos'>Henüz CSV yok.</span>"}</div>
  <h3>Kanıtlar (evidence/)</h3><div class="liste">${S.kanitlar.map(f => `<a href="/dosya/evidence/${encodeURI(f)}" target="_blank">${e(f)}</a>`).join("")}</div>
  <h3>Grafikler</h3><div class="uc">${S.grafikler.map(grafik).join("")}</div>
  <h3>Sistem bilgisi</h3><div class="terminal">${e(S.sistem || "Deney 0 henüz çalıştırılmadı.")}</div>`;
};

/* ---------------- baslat ---------------- */
(async () => {
  await durumYenile(); await komutlariYenile();
  setInterval(komutlariYenile, 1500); setInterval(durumYenile, 3000);
  git("dashboard");
})();
