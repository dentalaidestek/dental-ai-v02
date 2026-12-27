#!/usr/bin/env node
// V98 — postinstall yama yükleyici (kullanıcı talimatının derleme-zamanı ayağı:
// "her yeni APK derlerken bildirim sistemi kontrol edilsin").
//
// `npm ci`/`npm install` bu betiği çalıştırır (bkz. package.json "postinstall"):
//   (1) Yama zaten uygulanmışsa (kaynakta useKeyboardOverlap.ts var) sessiz çıkar.
//   (2) .patches/v98.xz.b64.part01..04'ü SHA256 ile doğrulayıp birleştirir,
//       xz'ten açar (xz CLI — GitHub Actions ubuntu runner'ında hazır), yamanın
//       kendi SHA256'sini doğrular ve `git apply` ile uygular. Repoda AYRI
//       push'lanan dosyalar --exclude ile atlanır: mobile/package.json (bu
//       betiği ve sürümü içerir), mobile/BILDIRIM_SISTEMI.md,
//       mobile/tests/notificationGuard.cjs,
//       mobile/tests/v98keyboardOverlapAndBadge.cjs (bunlar doğrudan push
//       edilen güncel sürümleriyle yaşar).
//   (3) Bildirim zinciri sözleşme testini (tests/notificationGuard.cjs)
//       çalıştırır — zincir kırıksa kurulum/derleme DURUR: bozuk bildirimli
//       APK sessizce üretilmez.
//   (4) Parçalar yoksa ve yama da uygulanmamışsa HATA verir: kaynak eksik,
//       APK asla eski kodla sessizce derlenmez.
//
// .patches/* depoda kaldığı sürece her npm ci (her Actions derlemesi, her
// yerel kurulum) V98 kaynak ağacını kurar. Kalıcı çözüm: .patches içeriği
// bir gün main'e squash-merge edilirse (guard sözleşmeleri aynen kalır) bu
// betik, package.json'daki postinstall satırı ve .patches/ birlikte
// kaldırılabilir — bkz. mobile/BILDIRIM_SISTEMI.md.
"use strict";
const { execFileSync, spawnSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const crypto = require("crypto");

const mobileRoot = path.resolve(__dirname, "..");        // .../mobile
const repoRoot = path.resolve(mobileRoot, "..");         // depo kökü

const PARTS = ["part01", "part02", "part03", "part04"].map((p) => `.patches/v98.xz.b64.${p}`);
const XZ_SHA256 = "905b9bb48ac8edda7c904695fb4c23367de2db22292f0894e2281473b3202999";
const PATCH_SHA256 = "1154eea126a8f7e5870ef4cd2e5ce1b72a810d0cd68f818288bcf1ed72b5f423";

// Repoda ayrı push'lanan dosyalar — yama bunlara dokunmaz.
const EXCLUDES = [
  "mobile/package.json",
  "mobile/BILDIRIM_SISTEMI.md",
  "mobile/tests/notificationGuard.cjs",
  "mobile/tests/v98keyboardOverlapAndBadge.cjs",
].flatMap((f) => ["--exclude", f]);

function log(msg) { console.log("[v98-patch] " + msg); }

function sh(cmd, args, opts) {
  return execFileSync(cmd, args, { cwd: repoRoot, stdio: ["ignore", "pipe", "pipe"], ...opts }).toString();
}

function main() {
  const applied = fs.existsSync(path.join(mobileRoot, "src", "useKeyboardOverlap.ts"));
  const partsPresent = PARTS.every((p) => fs.existsSync(path.join(repoRoot, p)));

  if (applied) {
    log("V98 kaynağı zaten ağaçta (src/useKeyboardOverlap.ts mevcut) — yama atlanır.");
    return;
  }
  if (!partsPresent) {
    throw new Error(
      "[v98-patch] V98 yaması uygulanmamış ama .patches/v98.xz.b64.part01..04 de yok — " +
      "kaynak eksik! Ya yama parçalarını geri getirin ya da V98'i kalıcı olarak " +
      "main'e taşıyın (bkz. mobile/BILDIRIM_SISTEMI.md). APK eski kodla sessizce " +
      "derlenmesin diye kurulum durduruldu."
    );
  }
  try { sh("git", ["rev-parse", "--is-inside-work-tree"]); }
  catch { throw new Error("[v98-patch] yama git çalışma ağacı gerektirir ama bulunamadı."); }

  // Parçaları birleştir ve SHA256 ile doğrula.
  const b64 = PARTS.map((p) =>
    fs.readFileSync(path.join(repoRoot, p), "utf8").replace(/\s+/g, "")
  ).join("");
  const xz = Buffer.from(b64, "base64");
  const xzSha = crypto.createHash("sha256").update(xz).digest("hex");
  if (xzSha !== XZ_SHA256) {
    throw new Error(`[v98-patch] .patches birleşimi SHA256 geçemedi (beklenen ${XZ_SHA256}, gelen ${xzSha}).`);
  }

  // xz'ten aç (xz CLI) ve yama SHA256'sini doğrula.
  let patchText;
  try { patchText = sh("xz", ["-dc"], { input: xz, stdio: ["pipe", "pipe", "pipe"], maxBuffer: 16 * 1024 * 1024 }); }
  catch (e) { throw new Error("[v98-patch] 'xz' CLI bulunamadı/çalışmadı — yükleyici xz gerektirir (Actions ubuntu'da hazır). " + (e && e.message ? e.message : "")); }
  const patchSha = crypto.createHash("sha256").update(Buffer.from(patchText, "utf8")).digest("hex");
  if (patchSha !== PATCH_SHA256) {
    throw new Error(`[v98-patch] yama SHA256 geçemedi (beklenen ${PATCH_SHA256}, gelen ${patchSha}).`);
  }

  // Geçici dosyaya yaz ve --check ile dene, sonra uygula.
  const tmpPatch = path.join(os.tmpdir(), "v98-" + Date.now() + ".patch");
  fs.writeFileSync(tmpPatch, patchText, "utf8");
  try {
    try { sh("git", ["apply", "--check", ...EXCLUDES, tmpPatch]); }
    catch {
      throw new Error(
        "[v98-patch] yama bu ağaca uygulanamadı (git apply --check başarısız). " +
        "Ağaç değişmiş olabilir — .patches parçalarını güncelleyin ya da V98'i " +
        "kalıcı olarak main'e taşıyın (bkz. mobile/BILDIRIM_SISTEMI.md)."
      );
    }
    sh("git", ["apply", ...EXCLUDES, tmpPatch]);
  } finally {
    try { fs.unlinkSync(tmpPatch); } catch {}
  }
  log("V98 yaması uygulandı (klavye kök çözümü + kırmızı daire rozeti + versionCode 98).");

  // Bildirim zinciri sözleşme testi — kırıksa kurulum/derleme durur.
  const result = spawnSync(
    process.execPath, ["--test", "tests/notificationGuard.cjs"],
    { cwd: mobileRoot, stdio: "inherit", env: process.env }
  );
  if (result.status !== 0) {
    throw new Error("[v98-patch] notificationGuard testi KIRMIZI — bildirim zinciri bozuk; APK DERLENMEZ. " +
      "Kural listesi: mobile/BILDIRIM_SISTEMI.md");
  }
  log("notificationGuard yeşil — bildirim zinciri sağlam.");
}

main();
