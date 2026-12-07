let cachedRows = [];

document.querySelectorAll(".algo-card").forEach((card) => {
    card.addEventListener("click", () => {
        document.querySelectorAll(".algo-card").forEach((c) => c.classList.remove("active"));
        card.classList.add("active");
        card.querySelector("input").checked = true;
    });
});

function getSelectedAlgo() {
    const checked = document.querySelector('input[name="algo"]:checked');
    return checked ? checked.value : "Huffman";
}

function fmtSize(bytes) {
    if (bytes === 0) return "0 B";
    const units = ["B", "KB", "MB", "GB"];
    let i = 0;
    let val = bytes;
    while (val >= 1024 && i < units.length - 1) {
        val /= 1024;
        i++;
    }
    return i === 0 ? `${val} B` : `${val.toFixed(2)} ${units[i]}`;
}

function writeLog(text, cls = "") {
    const box = document.getElementById("consoleLog");
    const now = new Date().toTimeString().split(" ")[0];
    const div = document.createElement("div");
    div.className = "log-line";
    div.innerHTML = `<span class="ts">[${now}]</span> <span class="${cls}">${text}</span>`;
    box.appendChild(div);
    box.scrollTop = box.scrollHeight;
}

function setStatus(text, busy = false) {
    document.getElementById("statusText").textContent = text;
    document.getElementById("statusDot").style.background = busy ? "#f59e0b" : "#10b981";
}

async function pickFile() {
    const res = await window.pywebview.api.pick_file();
    if (res && res.ok) {
        document.getElementById("fileName").textContent = res.name;
        document.getElementById("fileSize").textContent = `Ukuran berkas: ${fmtSize(res.size)}`;
        writeLog(`Memuat berkas: ${res.name} (${fmtSize(res.size)})`);
    }
}

async function runCompress() {
    const algo = getSelectedAlgo();
    setStatus(`Mengompres (${algo})...`, true);
    const res = await window.pywebview.api.compress(algo);
    setStatus("Selesai", false);

    if (!res.ok) {
        writeLog(`ERROR: ${res.error}`, "err");
        return;
    }

    const saving = res.in_size > 0 ? ((1 - res.out_size / res.in_size) * 100) : 0;
    document.getElementById("kpiIn").textContent = fmtSize(res.in_size);
    document.getElementById("kpiOut").textContent = fmtSize(res.out_size);
    const kpiSaving = document.getElementById("kpiSaving");
    kpiSaving.textContent = `${saving >= 0 ? "+" : ""}${saving.toFixed(2)}%`;
    kpiSaving.style.color = saving >= 0 ? "#10b981" : "#f87171";
    document.getElementById("kpiTime").textContent = `${res.time_ms} ms`;

    document.getElementById("crcLabel").textContent = `CRC32 Sumber (${res.algo}): ${res.crc32}`;
    const badge = document.getElementById("integrityBadge");
    if (saving >= 0) {
        badge.textContent = `Hemat ${saving.toFixed(2)}%`;
        badge.className = "badge-ok";
    } else {
        badge.textContent = `Bengkak ${Math.abs(saving).toFixed(2)}%`;
        badge.className = "badge-warn";
    }
    document.getElementById("progressBar").style.width = `${Math.min(100, Math.max(12, 100 - Math.abs(saving)))}%`;

    cachedRows = res.table || [];
    document.getElementById("symbolCount").textContent = `${res.unique_symbols} simbol unik`;
    renderTable(cachedRows);
    writeLog(`COMPRESS [${res.algo}] SUKSES -> ${res.out_name} (${saving.toFixed(2)}% dalam ${res.time_ms} ms)`, "ok");
}

async function runDecompress() {
    setStatus("Mendekompres...", true);
    const res = await window.pywebview.api.decompress();
    setStatus("Selesai", false);

    if (!res.ok) {
        writeLog(`ERROR: ${res.error}`, "err");
        return;
    }

    document.getElementById("kpiIn").textContent = fmtSize(res.in_size);
    document.getElementById("kpiOut").textContent = fmtSize(res.out_size);
    const kpiSaving = document.getElementById("kpiSaving");
    kpiSaving.textContent = "100% Utuh";
    kpiSaving.style.color = "#10b981";
    document.getElementById("kpiTime").textContent = `${res.time_ms} ms`;

    document.getElementById("crcLabel").textContent = `CRC32 Pulih (${res.algo}): ${res.crc32}`;
    const badge = document.getElementById("integrityBadge");
    badge.textContent = "Integritas: COCOK (100% IDENTIK)";
    badge.className = "badge-ok";
    document.getElementById("progressBar").style.width = "100%";

    cachedRows = res.table || [];
    document.getElementById("symbolCount").textContent = `${res.unique_symbols} simbol unik`;
    renderTable(cachedRows);
    writeLog(`DECOMPRESS [${res.algo}] SUKSES -> ${res.out_name} [CRC32 COCOK]`, "ok");
}

function renderTable(rows) {
    const tbody = document.getElementById("freqBody");
    if (!rows.length) {
        tbody.innerHTML = `<tr><td colspan="6" class="empty-msg">Tidak ada data byte untuk ditampilkan.</td></tr>`;
        return;
    }
    tbody.innerHTML = rows
        .map(
            (r) => `
      <tr>
        <td>${r.symbol}</td>
        <td>${r.dec_hex}</td>
        <td>${r.freq.toLocaleString("id-ID")}</td>
        <td>${r.weight}</td>
        <td><span class="code-pill">${r.code}</span></td>
        <td>${r.bits}</td>
      </tr>`
        )
        .join("");
}

function filterTable() {
    const q = document.getElementById("searchInput").value.toLowerCase();
    const filtered = cachedRows.filter(
        (r) => r.symbol.toLowerCase().includes(q) || r.code.includes(q) || r.dec_hex.toLowerCase().includes(q)
    );
    renderTable(filtered);
}

async function openOutputFolder() {
    await window.pywebview.api.open_folder();
}

async function resetUI() {
    await window.pywebview.api.reset_state();
    document.getElementById("fileName").textContent = "Pilih Berkas Target";
    document.getElementById("fileSize").textContent = "Klik untuk browse file (.txt, .pdf, .dct, dll)";
    document.getElementById("kpiIn").textContent = "—";
    document.getElementById("kpiOut").textContent = "—";
    document.getElementById("kpiSaving").textContent = "—";
    document.getElementById("kpiSaving").style.color = "#f1f5f9";
    document.getElementById("kpiTime").textContent = "—";
    document.getElementById("crcLabel").textContent = "CRC32 Checksum: Menunggu eksekusi...";
    document.getElementById("integrityBadge").textContent = "Standby";
    document.getElementById("integrityBadge").className = "badge-neutral";
    document.getElementById("progressBar").style.width = "0%";
    document.getElementById("symbolCount").textContent = "0 simbol unik";
    cachedRows = [];
    document.getElementById("freqBody").innerHTML = `<tr><td colspan="6" class="empty-msg">Jalankan proses kompresi atau dekompresi untuk menganalisis distribusi byte...</td></tr>`;
    setStatus("Sistem siap", false);
    writeLog("Tampilan direset.");
}