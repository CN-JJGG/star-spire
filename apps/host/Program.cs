using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Text.Json;

namespace StarSpire.Host;

/// <summary>外壳入口：先起 `python -m slay_web`，等 /api/health 200 再开窗；关窗先等后端收尾。</summary>
internal static class Program
{
    [STAThread]
    private static int Main(string[] args)
    {
        try
        {
            using var server = LauncherServer.Start(Options.Parse(args));
            return new App(server.Url).Run();
        }
        catch (Exception error)
        {
            LauncherServer.Log("fatal", error.ToString());
            System.Windows.MessageBox.Show(error.Message, "星际尖塔");
            return 1;
        }
    }
}

internal sealed record Options(string Python, string ServerDir, string? PortableRoot, int Port, bool Fixtures)
{
    public static Options Parse(string[] args)
    {
        var serverDir = FindServerDir();
        var fixtures = !args.Contains("--real");
        var explicitRoot = Environment.GetEnvironmentVariable("SLAY_PORTABLE_ROOT");
        var portableRoot = !string.IsNullOrEmpty(explicitRoot) ? Path.GetFullPath(explicitRoot) : null;
        if (!fixtures && serverDir is not null) portableRoot ??= FindPortableRoot(serverDir);
        var explicitPython = Environment.GetEnvironmentVariable("SLAY_PYTHON");
        string python;
        if (explicitPython is not null && File.Exists(explicitPython)) python = Path.GetFullPath(explicitPython);
        else
        {
            var bundled = portableRoot is null || fixtures ? null : BundledPython(portableRoot);
            python = bundled is not null && File.Exists(bundled) ? bundled : "python";
        }
        var at = Array.IndexOf(args, "--port");
        var port = at >= 0 && at + 1 < args.Length && int.TryParse(args[at + 1], out var parsed) ? parsed : 0;
        return new Options(python, serverDir ?? Environment.CurrentDirectory, portableRoot, port, fixtures);
    }

    private static bool HasServer(string dir) => File.Exists(Path.Combine(dir, "server", "slay_web", "__main__.py"));

    private static string? FindServerDir()
    {
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir is not null; dir = dir.Parent)
        {
            if (HasServer(dir.FullName)) return Path.Combine(dir.FullName, "server");
        }
        return null;
    }

    private static string BundledPython(string root) => Path.Combine(root, "Runtime", "Python", "python.exe");

    private static string? FindPortableRoot(string serverDir)
    {
        // 构建输出也有 server/。优先用同一输出根的 runtime，再沿父目录找 checkout。
        for (var dir = Directory.GetParent(serverDir); dir is not null; dir = dir.Parent)
        {
            if (!HasServer(dir.FullName)) continue;
            var candidate = Path.Combine(dir.FullName, "runtime");
            // 与 server/slay_web/layout.py 的完整安装标志一致。
            if (File.Exists(Path.Combine(candidate, "Runtime", "Archipelago", "Generate.py"))
                && File.Exists(BundledPython(candidate))) return candidate;
        }
        return null;
    }
}

/// <summary>python -m slay_web 子进程：从 8770 起自增找空闲端口，健康检查通过才算起来；Dispose 先等待优雅退出，超时再收进程树。</summary>
internal sealed class LauncherServer : IDisposable
{
    private static readonly HttpClient Http = new(new HttpClientHandler
    {
        UseProxy = false,
        AllowAutoRedirect = false,
    }) { Timeout = TimeSpan.FromSeconds(2) };
    private static readonly TimeSpan ShutdownTimeout = TimeSpan.FromSeconds(130);
    private readonly Process process;

    public string Url { get; }

    private LauncherServer(Process process, string url)
    {
        this.process = process;
        Url = url;
    }

    public static LauncherServer Start(Options options)
    {
        var first = options.Port > 0 ? options.Port : 8770;
        for (var port = first; port < first + 20; port++)
        {
            var url = $"http://127.0.0.1:{port}/";
            var info = new ProcessStartInfo(options.Python)
            {
                WorkingDirectory = options.ServerDir,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardInput = true,
                StandardInputEncoding = new System.Text.UTF8Encoding(false),
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = System.Text.Encoding.UTF8,
                StandardErrorEncoding = System.Text.Encoding.UTF8,
            };
            if (options.PortableRoot is not null) info.Environment["SLAY_PORTABLE_ROOT"] = options.PortableRoot;
            if (Path.IsPathFullyQualified(options.Python)) info.Environment["SLAY_PYTHON"] = options.Python;
            // 便携 Python 的 _pth 隔离模式不会将工作目录加入模块搜索路径。
            foreach (var arg in new[] { "-B", "-X", "utf8", "-c",
                "import os, runpy, sys; sys.path.insert(0, os.getcwd()); runpy.run_module('slay_web', run_name='__main__', alter_sys=True)",
                "--port", port.ToString(), "--parent-stdin" }) info.ArgumentList.Add(arg);
            if (options.Fixtures) info.ArgumentList.Add("--fixtures");
            var process = Process.Start(info) ?? throw new InvalidOperationException("无法启动后端进程。");
            process.OutputDataReceived += (_, e) => Log("out", e.Data);
            process.ErrorDataReceived += (_, e) => Log("err", e.Data);
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
            if (WaitHealthy(url, process)) return new LauncherServer(process, url);
            try { if (!process.HasExited) process.Kill(entireProcessTree: true); } catch (InvalidOperationException) { }
            process.Dispose();
        }
        throw new InvalidOperationException($"后端没有在 {first}–{first + 19} 内起来，请检查 {Path.Combine(Path.GetTempPath(), "star-spire", "host.log")}。");
    }

    private static bool WaitHealthy(string url, Process process)
    {
        var deadline = DateTime.UtcNow.AddSeconds(20);
        while (DateTime.UtcNow < deadline && !process.HasExited)
        {
            try
            {
                using var response = Http.GetAsync(url + "api/health").GetAwaiter().GetResult();
                if (response.IsSuccessStatusCode)
                {
                    using var body = JsonDocument.Parse(response.Content.ReadAsStream());
                    if (body.RootElement.ValueKind == JsonValueKind.Object &&
                        body.RootElement.TryGetProperty("pid", out var pid) &&
                        pid.ValueKind == JsonValueKind.Number && pid.TryGetInt32(out var value) &&
                        value == process.Id && !process.HasExited) return true;
                }
            }
            catch (HttpRequestException) { }
            catch (TaskCanceledException) { }
            catch (JsonException) { }
            Thread.Sleep(150);
        }
        return false;
    }

    public static void Log(string kind, string? line)
    {
        if (line is null) return;
        try
        {
            var folder = Path.Combine(Path.GetTempPath(), "star-spire");
            Directory.CreateDirectory(folder);
            File.AppendAllText(Path.Combine(folder, "host.log"), $"{DateTime.Now:HH:mm:ss} {kind} {line}\n");
        }
        catch (IOException) { }
    }

    public void Dispose()
    {
        try
        {
            // EOF on this private pipe is the shutdown request; no network endpoint is involved.
            process.StandardInput.Close();
            using var timeout = new CancellationTokenSource(ShutdownTimeout);
            process.WaitForExitAsync(timeout.Token).GetAwaiter().GetResult();
            if (process.ExitCode != 0) Log("shutdown", $"Backend exited with code {process.ExitCode}.");
        }
        catch (Exception error) when (error is IOException or OperationCanceledException)
        {
            Log("shutdown", error.Message);
            try { if (!process.HasExited) process.Kill(entireProcessTree: true); }
            catch (InvalidOperationException) { }
            catch (System.ComponentModel.Win32Exception killError) { Log("shutdown", killError.Message); }
        }
        finally { process.Dispose(); }
    }
}
