using System.Diagnostics;
using System.IO;
using System.Net.Http;

namespace StarSpire.Host;

/// <summary>外壳入口：先起 `python -m slay_web`，等 /api/health 200 再开窗；关窗即收子进程。</summary>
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

internal sealed record Options(string Python, string ServerDir, int Port, bool Fixtures)
{
    public static Options Parse(string[] args)
    {
        var serverDir = FindServerDir();
        var root = serverDir is null ? null : Directory.GetParent(serverDir)?.FullName;
        var python = Environment.GetEnvironmentVariable("SLAY_PYTHON")
            ?? (root is null ? "python" : Path.Combine(root, "_素材库", "Runtime", "Python", "python.exe"));
        if (!File.Exists(python)) python = "python";
        var at = Array.IndexOf(args, "--port");
        var port = at >= 0 && at + 1 < args.Length && int.TryParse(args[at + 1], out var parsed) ? parsed : 0;
        return new Options(python, serverDir ?? Environment.CurrentDirectory, port, !args.Contains("--real"));
    }

    /// <summary>server/：exe 旁边那份（发布时复制过去），否则沿当前目录向上找。</summary>
    private static string? FindServerDir()
    {
        var packaged = Path.Combine(AppContext.BaseDirectory, "server");
        if (File.Exists(Path.Combine(packaged, "slay_web", "__main__.py"))) return packaged;
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir is not null; dir = dir.Parent)
        {
            var candidate = Path.Combine(dir.FullName, "server");
            if (File.Exists(Path.Combine(candidate, "slay_web", "__main__.py"))) return candidate;
        }
        return null;
    }
}

/// <summary>python -m slay_web 子进程：从 8770 起自增找空闲端口，健康检查通过才算起来；Dispose 即整棵进程树收掉。</summary>
internal sealed class LauncherServer : IDisposable
{
    private static readonly HttpClient Http = new() { Timeout = TimeSpan.FromSeconds(2) };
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
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = System.Text.Encoding.UTF8,
                StandardErrorEncoding = System.Text.Encoding.UTF8,
            };
            foreach (var arg in new[] { "-m", "slay_web", "--port", port.ToString() }) info.ArgumentList.Add(arg);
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
                if (Http.GetAsync(url + "api/health").GetAwaiter().GetResult().IsSuccessStatusCode) return true;
            }
            catch (HttpRequestException) { }
            catch (TaskCanceledException) { }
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
        try { if (!process.HasExited) process.Kill(entireProcessTree: true); } catch (InvalidOperationException) { }
        process.Dispose();
    }
}
