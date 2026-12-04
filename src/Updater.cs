// GitHub Releases auto-updater. Downloads and verifies SHA-256 before user-confirmed restart.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

namespace AutoGuard
{
    sealed class UpdateSnapshot
    {
        public string State = "idle";
        public string CurrentVersion = Protection.BuildId;
        public string AvailableVersion = "";
        public string Message = "Not checked yet.";
        public string ReleaseNotes = "";
        public string ReleaseUrl = "";
        public string CheckedAt = "";
        public string StagedPath = "";
        public string ExpectedSha256 = "";
        public bool Ready;

        public UpdateSnapshot Clone()
        {
            return (UpdateSnapshot)MemberwiseClone();
        }
    }

    static class Updater
    {
        public const string DefaultRepo = "Shinji11111/AutoGuard";
        const int RequestTimeoutMs = 15000;
        const int DownloadTimeoutMs = 120000;
        const int MinBinaryBytes = 65536;

        static readonly object stateLock = new object();
        static UpdateSnapshot current = new UpdateSnapshot();
        static int checkBusy;
        static int installBusy;

        public static UpdateSnapshot Current
        {
            get { lock (stateLock) return current.Clone(); }
        }

        static void Publish(UpdateSnapshot next, Action<UpdateSnapshot> onChanged)
        {
            UpdateSnapshot copy;
            lock (stateLock)
            {
                current = next;
                copy = current.Clone();
            }
            if (onChanged != null)
            {
                try { onChanged(copy); }
                catch (Exception ex) { Log.Write("Update notification callback failed: " + ex.Message); }
            }
        }

        internal static int CompareVersions(string left, string right)
        {
            int[] a = ParseVersionParts(left);
            int[] b = ParseVersionParts(right);
            int count = Math.Max(a.Length, b.Length);
            for (int i = 0; i < count; i++)
            {
                int va = i < a.Length ? a[i] : 0;
                int vb = i < b.Length ? b[i] : 0;
                if (va != vb) return va < vb ? -1 : 1;
            }
            return 0;
        }

        static int[] ParseVersionParts(string raw)
        {
            string text = (raw ?? "").Trim();
            if (text.StartsWith("v", StringComparison.OrdinalIgnoreCase)) text = text.Substring(1);
            int dash = text.IndexOf('-');
            if (dash > 0) text = text.Substring(0, dash);
            string[] tokens = text.Split('.');
            var parts = new List<int>();
            for (int i = 0; i < tokens.Length; i++)
            {
                int value;
                if (int.TryParse(tokens[i], NumberStyles.Integer, CultureInfo.InvariantCulture, out value) && value >= 0)
                    parts.Add(value);
                else
                    parts.Add(0);
            }
            return parts.ToArray();
        }

        internal static string ParseSha256Text(string content)
        {
            if (string.IsNullOrEmpty(content)) return null;
            string[] lines = content.Replace("\r", "").Split('\n');
            for (int i = 0; i < lines.Length; i++)
            {
                string line = lines[i].Trim();
                if (line.Length == 0) continue;
                Match match = Regex.Match(line, "^([0-9a-fA-F]{64})(?:\\s+\\*?(.+))?$");
                if (match.Success) return match.Groups[1].Value.ToLowerInvariant();
            }
            return null;
        }

        internal static bool AllowedDownloadUrl(string url)
        {
            Uri uri;
            if (string.IsNullOrEmpty(url) || !Uri.TryCreate(url, UriKind.Absolute, out uri)) return false;
            if (!string.Equals(uri.Scheme, "https", StringComparison.OrdinalIgnoreCase)) return false;
            string host = (uri.Host ?? "").ToLowerInvariant();
            if (host == "api.github.com" || host == "github.com") return true;
            return host == "githubusercontent.com" || host.EndsWith(".githubusercontent.com", StringComparison.Ordinal);
        }

        internal static bool ParseReleaseJson(string json, out string tag, out string notes, out string htmlUrl, out string exeUrl, out string shaUrl, out string error)
        {
            tag = ""; notes = ""; htmlUrl = ""; exeUrl = ""; shaUrl = ""; error = "";
            if (string.IsNullOrEmpty(json)) { error = "Empty GitHub release response."; return false; }
            try
            {
                var serializer = new JavaScriptSerializer();
                serializer.MaxJsonLength = 4 * 1024 * 1024;
                var root = serializer.DeserializeObject(json) as Dictionary<string, object>;
                if (root == null) { error = "Unexpected GitHub release payload."; return false; }
                object rawObj;
                if (root.TryGetValue("draft", out rawObj) && rawObj is bool && (bool)rawObj)
                {
                    error = "Latest release is still a draft.";
                    return false;
                }
                tag = root.TryGetValue("tag_name", out rawObj) && rawObj != null ? rawObj.ToString().Trim() : "";
                if (tag.Length == 0) { error = "Release tag missing from GitHub response."; return false; }
                notes = root.TryGetValue("body", out rawObj) && rawObj != null ? rawObj.ToString() : "";
                htmlUrl = root.TryGetValue("html_url", out rawObj) && rawObj != null ? rawObj.ToString().Trim() : "";
                if (htmlUrl.Length > 0 && !AllowedDownloadUrl(htmlUrl)) htmlUrl = "";

                object assetsObj;
                if (!root.TryGetValue("assets", out assetsObj))
                {
                    error = "Release has no attached assets.";
                    return false;
                }
                var assets = assetsObj as object[];
                if (assets == null)
                {
                    var list = assetsObj as ArrayList;
                    if (list != null) assets = list.ToArray();
                }
                if (assets == null || assets.Length == 0)
                {
                    error = "Release has no attached assets.";
                    return false;
                }
                for (int i = 0; i < assets.Length; i++)
                {
                    var asset = assets[i] as Dictionary<string, object>;
                    if (asset == null) continue;
                    string name = asset.TryGetValue("name", out rawObj) && rawObj != null ? rawObj.ToString().Trim() : "";
                    string url = asset.TryGetValue("browser_download_url", out rawObj) && rawObj != null ? rawObj.ToString().Trim() : "";
                    if (string.Equals(name, "AutoGuard.exe", StringComparison.OrdinalIgnoreCase)) exeUrl = url;
                    else if (string.Equals(name, "AutoGuard.exe.sha256", StringComparison.OrdinalIgnoreCase)) shaUrl = url;
                }
                if (exeUrl.Length == 0 || shaUrl.Length == 0)
                {
                    error = "Release is missing AutoGuard.exe or AutoGuard.exe.sha256.";
                    return false;
                }
                if (!AllowedDownloadUrl(exeUrl) || !AllowedDownloadUrl(shaUrl))
                {
                    error = "Release asset URL is outside allowed GitHub HTTPS hosts.";
                    return false;
                }
                return true;
            }
            catch (Exception ex)
            {
                error = "Could not parse GitHub release metadata: " + ex.Message;
                return false;
            }
        }

        internal static string ComputeSha256(string path)
        {
            using (var sha = SHA256.Create())
            using (var stream = File.OpenRead(path))
            {
                byte[] hash = sha.ComputeHash(stream);
                return BitConverter.ToString(hash).Replace("-", "").ToLowerInvariant();
            }
        }

        internal static bool HasPeHeader(string path)
        {
            using (var stream = File.OpenRead(path))
            {
                int b0 = stream.ReadByte();
                int b1 = stream.ReadByte();
                return b0 == 'M' && b1 == 'Z';
            }
        }

        internal static bool VerifyBinary(string path, string expectedSha256, int minBytes = MinBinaryBytes)
        {
            if (string.IsNullOrEmpty(path) || string.IsNullOrEmpty(expectedSha256) || !File.Exists(path)) return false;
            try
            {
                var info = new FileInfo(path);
                if (info.Length < minBytes) return false;
                if (!HasPeHeader(path)) return false;
                return string.Equals(ComputeSha256(path), expectedSha256.Trim(), StringComparison.OrdinalIgnoreCase);
            }
            catch
            {
                return false;
            }
        }

        static HttpWebRequest CreateRequest(string url, string accept, int timeoutMs)
        {
            ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072;
            var request = (HttpWebRequest)WebRequest.Create(url);
            request.Method = "GET";
            request.UserAgent = "AutoGuard/" + Protection.BuildId;
            if (!string.IsNullOrEmpty(accept)) request.Accept = accept;
            request.Timeout = timeoutMs;
            request.ReadWriteTimeout = timeoutMs;
            request.AllowAutoRedirect = true;
            return request;
        }

        static string DownloadText(string url, string accept)
        {
            if (!AllowedDownloadUrl(url)) throw new InvalidOperationException("Blocked untrusted update URL.");
            HttpWebRequest request = CreateRequest(url, accept, RequestTimeoutMs);
            using (var response = (HttpWebResponse)request.GetResponse())
            {
                if (!AllowedDownloadUrl(response.ResponseUri.AbsoluteUri))
                    throw new InvalidOperationException("Redirected to untrusted update host.");
                using (var reader = new StreamReader(response.GetResponseStream(), Encoding.UTF8))
                    return reader.ReadToEnd();
            }
        }

        static void DownloadFile(string url, string destination)
        {
            if (!AllowedDownloadUrl(url)) throw new InvalidOperationException("Blocked untrusted download URL.");
            HttpWebRequest request = CreateRequest(url, "application/octet-stream", DownloadTimeoutMs);
            using (var response = (HttpWebResponse)request.GetResponse())
            {
                if (!AllowedDownloadUrl(response.ResponseUri.AbsoluteUri))
                    throw new InvalidOperationException("Redirected to untrusted download host.");
                using (Stream input = response.GetResponseStream())
                using (var output = File.Create(destination))
                {
                    byte[] buffer = new byte[65536];
                    int read;
                    while ((read = input.Read(buffer, 0, buffer.Length)) > 0)
                        output.Write(buffer, 0, read);
                }
            }
        }

        static string SafeTag(string tag)
        {
            string clean = Regex.Replace((tag ?? "").Trim(), "[^0-9A-Za-z._-]", "_");
            return clean.Length > 0 ? clean : "latest";
        }

        public static void CheckAsync(string repo, bool manual, Action<UpdateSnapshot> onChanged)
        {
            if (Interlocked.CompareExchange(ref checkBusy, 1, 0) != 0) return;
            ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    RunCheck(repo, manual, onChanged);
                }
                finally
                {
                    Interlocked.Exchange(ref checkBusy, 0);
                }
            });
        }

        static void RunCheck(string repo, bool manual, Action<UpdateSnapshot> onChanged)
        {
            string checkedAt = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss");
            if (string.IsNullOrEmpty(repo) || repo.IndexOf("__GITHUB_OWNER__", StringComparison.Ordinal) >= 0 || repo.IndexOf('/') <= 0)
            {
                Publish(new UpdateSnapshot
                {
                    State = "error",
                    CurrentVersion = Protection.BuildId,
                    Message = "GitHub repository is not configured.",
                    CheckedAt = checkedAt
                }, onChanged);
                return;
            }
            Publish(new UpdateSnapshot
            {
                State = "checking",
                CurrentVersion = Protection.BuildId,
                Message = "Checking GitHub for updates...",
                CheckedAt = checkedAt
            }, onChanged);

            try
            {
                string apiUrl = "https://api.github.com/repos/" + repo + "/releases/latest";
                string json = DownloadText(apiUrl, "application/vnd.github+json");
                string tag, notes, htmlUrl, exeUrl, shaUrl, parseErr;
                if (!ParseReleaseJson(json, out tag, out notes, out htmlUrl, out exeUrl, out shaUrl, out parseErr))
                {
                    Publish(new UpdateSnapshot
                    {
                        State = "error",
                        CurrentVersion = Protection.BuildId,
                        Message = parseErr,
                        CheckedAt = checkedAt
                    }, onChanged);
                    return;
                }

                string displayTag = tag.StartsWith("v", StringComparison.OrdinalIgnoreCase) ? tag.Substring(1) : tag;
                if (CompareVersions(tag, Protection.BuildId) <= 0)
                {
                    Publish(new UpdateSnapshot
                    {
                        State = "current",
                        CurrentVersion = Protection.BuildId,
                        AvailableVersion = displayTag,
                        ReleaseUrl = htmlUrl,
                        Message = "Up to date (v" + Protection.BuildId + ").",
                        CheckedAt = checkedAt
                    }, onChanged);
                    if (manual) Log.Write("Update check: AutoGuard v" + Protection.BuildId + " is up to date.");
                    return;
                }

                string shaText = DownloadText(shaUrl, "text/plain");
                string expectedSha = ParseSha256Text(shaText);
                if (string.IsNullOrEmpty(expectedSha))
                {
                    Publish(new UpdateSnapshot
                    {
                        State = "error",
                        CurrentVersion = Protection.BuildId,
                        AvailableVersion = displayTag,
                        ReleaseUrl = htmlUrl,
                        Message = "Release v" + displayTag + " checksum file is invalid.",
                        CheckedAt = checkedAt
                    }, onChanged);
                    return;
                }

                Directory.CreateDirectory(Paths.UpdatesDir);
                string staged = Path.Combine(Paths.UpdatesDir, "AutoGuard-" + SafeTag(tag) + ".exe");
                if (!VerifyBinary(staged, expectedSha))
                {
                    Publish(new UpdateSnapshot
                    {
                        State = "downloading",
                        CurrentVersion = Protection.BuildId,
                        AvailableVersion = displayTag,
                        ReleaseUrl = htmlUrl,
                        Message = "Downloading AutoGuard v" + displayTag + "...",
                        CheckedAt = checkedAt
                    }, onChanged);

                    string part = staged + ".part";
                    if (File.Exists(part)) File.Delete(part);
                    DownloadFile(exeUrl, part);
                    if (!VerifyBinary(part, expectedSha))
                    {
                        try { File.Delete(part); }
                        catch (Exception ex) { Log.Write("Could not delete invalid update download: " + ex.Message); }
                        Publish(new UpdateSnapshot
                        {
                            State = "error",
                            CurrentVersion = Protection.BuildId,
                            AvailableVersion = displayTag,
                            ReleaseUrl = htmlUrl,
                            Message = "Downloaded update failed SHA-256 verification and was discarded.",
                            CheckedAt = checkedAt
                        }, onChanged);
                        return;
                    }
                    if (File.Exists(staged)) File.Delete(staged);
                    File.Move(part, staged);
                }

                Publish(new UpdateSnapshot
                {
                    State = "ready",
                    CurrentVersion = Protection.BuildId,
                    AvailableVersion = displayTag,
                    ReleaseNotes = notes,
                    ReleaseUrl = htmlUrl,
                    StagedPath = staged,
                    ExpectedSha256 = expectedSha,
                    Ready = true,
                    Message = "Update v" + displayTag + " downloaded and verified. Click Install & restart when ready (MT5 stays open).",
                    CheckedAt = checkedAt
                }, onChanged);
                Log.Write("Update v" + displayTag + " downloaded and verified (SHA-256 " + expectedSha.Substring(0, 12) + "...). Ready to install.");
            }
            catch (WebException ex)
            {
                string detail = ex.Message;
                var http = ex.Response as HttpWebResponse;
                if (http != null)
                {
                    if (http.StatusCode == HttpStatusCode.NotFound) detail = "No published GitHub release found yet.";
                    else detail = "GitHub returned HTTP " + (int)http.StatusCode + ".";
                }
                Publish(new UpdateSnapshot
                {
                    State = "error",
                    CurrentVersion = Protection.BuildId,
                    Message = "Update check failed: " + detail,
                    CheckedAt = checkedAt
                }, onChanged);
                if (manual) Log.Write("Update check failed: " + detail);
            }
            catch (Exception ex)
            {
                Publish(new UpdateSnapshot
                {
                    State = "error",
                    CurrentVersion = Protection.BuildId,
                    Message = "Update check failed: " + ex.Message,
                    CheckedAt = checkedAt
                }, onChanged);
                if (manual) Log.Write("Update check failed: " + ex.Message);
            }
        }

        static string PsSingleQuote(string value)
        {
            return "'" + (value ?? "").Replace("'", "''") + "'";
        }

        internal static string BuildApplyScript(int parentPid, string targetExe, string stagedExe, string expectedSha256)
        {
            var sb = new StringBuilder();
            sb.AppendLine("$ErrorActionPreference = 'Stop'");
            sb.AppendLine("$parentPid = " + parentPid.ToString(CultureInfo.InvariantCulture));
            sb.AppendLine("$target = " + PsSingleQuote(targetExe));
            sb.AppendLine("$staged = " + PsSingleQuote(stagedExe));
            sb.AppendLine("$expected = " + PsSingleQuote(expectedSha256.ToLowerInvariant()));
            sb.AppendLine("$backup = $target + '.bak'");
            sb.AppendLine("for ($i = 0; $i -lt 80; $i++) {");
            sb.AppendLine("    if (!(Get-Process -Id $parentPid -ErrorAction SilentlyContinue)) { break }");
            sb.AppendLine("    Start-Sleep -Milliseconds 250");
            sb.AppendLine("}");
            sb.AppendLine("foreach ($p in Get-CimInstance Win32_Process -Filter \"Name='AutoGuard.exe'\" -ErrorAction SilentlyContinue) {");
            sb.AppendLine("    if ($p.ExecutablePath -and [string]::Equals($p.ExecutablePath, $target, [StringComparison]::OrdinalIgnoreCase)) {");
            sb.AppendLine("        try { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue } catch { Write-Verbose $_.Exception.Message }");
            sb.AppendLine("    }");
            sb.AppendLine("}");
            sb.AppendLine("Start-Sleep -Milliseconds 400");
            sb.AppendLine("if (!(Test-Path -LiteralPath $staged)) { exit 1 }");
            sb.AppendLine("$stagedHash = (Get-FileHash -LiteralPath $staged -Algorithm SHA256).Hash.ToLowerInvariant()");
            sb.AppendLine("if ($stagedHash -ne $expected) { exit 2 }");
            sb.AppendLine("if (Test-Path -LiteralPath $target) { Copy-Item -LiteralPath $target -Destination $backup -Force }");
            sb.AppendLine("try {");
            sb.AppendLine("    for ($attempt = 0; $attempt -lt 20; $attempt++) {");
            sb.AppendLine("        try { Copy-Item -LiteralPath $staged -Destination $target -Force; break }");
            sb.AppendLine("        catch { if ($attempt -eq 19) { throw }; Start-Sleep -Milliseconds 300 }");
            sb.AppendLine("    }");
            sb.AppendLine("    $newHash = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()");
            sb.AppendLine("    if ($newHash -ne $expected) { throw 'Replaced executable checksum mismatch' }");
            sb.AppendLine("    if (Test-Path -LiteralPath $backup) { Remove-Item -LiteralPath $backup -Force -ErrorAction SilentlyContinue }");
            sb.AppendLine("    Remove-Item -LiteralPath $staged -Force -ErrorAction SilentlyContinue");
            sb.AppendLine("} catch {");
            sb.AppendLine("    if (Test-Path -LiteralPath $backup) { Copy-Item -LiteralPath $backup -Destination $target -Force -ErrorAction SilentlyContinue }");
            sb.AppendLine("    throw");
            sb.AppendLine("}");
            sb.AppendLine("Start-Process -FilePath $target");
            sb.AppendLine("Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue");
            return sb.ToString();
        }

        public static bool StartInstall(string targetExe, out string error)
        {
            error = "";
            if (Interlocked.CompareExchange(ref installBusy, 1, 0) != 0)
            {
                error = "Update installation is already in progress.";
                return false;
            }
            UpdateSnapshot snap = Current;
            if (!snap.Ready || string.IsNullOrEmpty(snap.StagedPath) || string.IsNullOrEmpty(snap.ExpectedSha256))
            {
                Interlocked.Exchange(ref installBusy, 0);
                error = "No verified update is staged for installation.";
                return false;
            }
            if (!VerifyBinary(snap.StagedPath, snap.ExpectedSha256))
            {
                Interlocked.Exchange(ref installBusy, 0);
                error = "Staged update binary failed verification; check for updates again.";
                return false;
            }
            try
            {
                Directory.CreateDirectory(Paths.UpdatesDir);
                string scriptPath = Path.Combine(Paths.UpdatesDir, "apply-update.ps1");
                int pid = Process.GetCurrentProcess().Id;
                File.WriteAllText(scriptPath, BuildApplyScript(pid, targetExe, snap.StagedPath, snap.ExpectedSha256), new UTF8Encoding(false));
                var psi = new ProcessStartInfo("powershell.exe", "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"" + scriptPath + "\"");
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                Process.Start(psi);
                Publish(new UpdateSnapshot
                {
                    State = "applying",
                    CurrentVersion = snap.CurrentVersion,
                    AvailableVersion = snap.AvailableVersion,
                    ReleaseUrl = snap.ReleaseUrl,
                    Message = "Installing v" + snap.AvailableVersion + " and restarting AutoGuard...",
                    CheckedAt = snap.CheckedAt
                }, null);
                return true;
            }
            catch (Exception ex)
            {
                Interlocked.Exchange(ref installBusy, 0);
                error = "Could not launch update installer: " + ex.Message;
                return false;
            }
        }
    }
}
