using System;
using System.IO;
using System.Text;
using AutoGuard;

class UpdaterTests
{
    static void Check(bool condition, string label)
    {
        if (!condition) throw new Exception(label);
        Console.WriteLine("PASS " + label);
    }

    static void Main()
    {
        Check(Updater.CompareVersions("4.81", "4.80") > 0, "4.81 is newer than 4.80");
        Check(Updater.CompareVersions("v4.81", "4.81") == 0, "v4.81 equals 4.81");
        Check(Updater.CompareVersions("4.10", "4.9") > 0, "4.10 is newer than 4.9 numerically");
        Check(Updater.CompareVersions("4.81.1", "4.81") > 0, "4.81.1 is newer than 4.81");
        Check(Updater.CompareVersions("4.80", "4.81") < 0, "4.80 is older than 4.81");

        string sampleHash = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
        Check(Updater.ParseSha256Text(sampleHash.ToUpperInvariant() + "  AutoGuard.exe\n") == sampleHash, "parses gnu sha256 line");
        Check(Updater.ParseSha256Text(sampleHash) == sampleHash, "parses bare sha256 hash");
        Check(Updater.ParseSha256Text("not-a-hash") == null, "rejects invalid sha256");
        Check(Updater.ParseSha256Text("012345") == null, "rejects short sha256");

        Check(Updater.AllowedDownloadUrl("https://github.com/user/AutoGuard/releases/download/v4.82/AutoGuard.exe"), "allows github.com https");
        Check(Updater.AllowedDownloadUrl("https://objects.githubusercontent.com/github-production-release-asset/123"), "allows objects.githubusercontent.com https");
        Check(!Updater.AllowedDownloadUrl("http://github.com/user/AutoGuard/releases/download/v4.82/AutoGuard.exe"), "rejects plain http");
        Check(!Updater.AllowedDownloadUrl("https://evil.example.com/AutoGuard.exe"), "rejects untrusted host");

        string releaseJson = @"{
            ""tag_name"": ""v4.82"",
            ""draft"": false,
            ""html_url"": ""https://github.com/test/AutoGuard/releases/tag/v4.82"",
            ""body"": ""Release notes"",
            ""assets"": [
                { ""name"": ""AutoGuard.exe"", ""browser_download_url"": ""https://github.com/test/AutoGuard/releases/download/v4.82/AutoGuard.exe"" },
                { ""name"": ""AutoGuard.exe.sha256"", ""browser_download_url"": ""https://github.com/test/AutoGuard/releases/download/v4.82/AutoGuard.exe.sha256"" }
            ]
        }";
        string tag, notes, htmlUrl, exeUrl, shaUrl, err;
        Check(Updater.ParseReleaseJson(releaseJson, out tag, out notes, out htmlUrl, out exeUrl, out shaUrl, out err) &&
              tag == "v4.82" && exeUrl.EndsWith("AutoGuard.exe") && shaUrl.EndsWith("AutoGuard.exe.sha256"),
              "parses valid GitHub release JSON");

        string missingShaJson = @"{ ""tag_name"": ""v4.82"", ""assets"": [{ ""name"": ""AutoGuard.exe"", ""browser_download_url"": ""https://github.com/test/AutoGuard/releases/download/v4.82/AutoGuard.exe"" }] }";
        Check(!Updater.ParseReleaseJson(missingShaJson, out tag, out notes, out htmlUrl, out exeUrl, out shaUrl, out err), "missing sha256 asset fails closed");

        string badHostJson = @"{ ""tag_name"": ""v4.82"", ""assets"": [{ ""name"": ""AutoGuard.exe"", ""browser_download_url"": ""https://evil.example.com/AutoGuard.exe"" }, { ""name"": ""AutoGuard.exe.sha256"", ""browser_download_url"": ""https://github.com/test/AutoGuard/releases/download/v4.82/AutoGuard.exe.sha256"" }] }";
        Check(!Updater.ParseReleaseJson(badHostJson, out tag, out notes, out htmlUrl, out exeUrl, out shaUrl, out err), "untrusted asset host fails closed");

        string tempDir = Path.Combine(Path.GetTempPath(), "autoguard-updater-tests-" + Guid.NewGuid());
        Directory.CreateDirectory(tempDir);
        try
        {
            string fakeExe = Path.Combine(tempDir, "fake.exe");
            byte[] bytes = new byte[70000];
            bytes[0] = (byte)'M';
            bytes[1] = (byte)'Z';
            File.WriteAllBytes(fakeExe, bytes);
            string hash = Updater.ComputeSha256(fakeExe);
            Check(Updater.VerifyBinary(fakeExe, hash), "verifies matching MZ binary and SHA-256");
            Check(!Updater.VerifyBinary(fakeExe, sampleHash), "rejects checksum mismatch");
            bytes[0] = (byte)'X';
            File.WriteAllBytes(fakeExe, bytes);
            Check(!Updater.VerifyBinary(fakeExe, Updater.ComputeSha256(fakeExe)), "rejects non-MZ binary");

            string script = Updater.BuildApplyScript(12345, @"C:\AutoGuard\AutoGuard.exe", fakeExe, hash);
            Check(script.Contains(hash) && script.Contains("AutoGuard.exe") && !script.Contains("terminal64"),
                  "apply script verifies checksum and never touches terminal64");
        }
        finally
        {
            try { Directory.Delete(tempDir, true); } catch { }
        }
    }
}
