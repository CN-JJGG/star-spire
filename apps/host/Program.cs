using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Net.Sockets;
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

internal sealed record Options(string Python, string ServerDir, int Port, bool Fixtures)
{
    public static Options Parse(string[] args)
    {
        var serverDir = FindServerDir() ?? throw new DirectoryNotFoundException("找不到后端。请从星际尖塔仓库根目录运行启动器。");
        var root = Directory.GetParent(serverDir)!.FullName;
        var python = FindPython(root);
        var at = Array.IndexOf(args, "--port");
        var port = at >= 0 && at + 1 < args.Length && int.TryParse(args[at + 1], out var parsed) ? parsed : 0;
        return new Options(python, serverDir, port, args.Contains("--fixtures") && !args.Contains("--real"));
    }

    private static string FindPython(string root)
    {
        var explicitPython = Environment.GetEnvironmentVariable("SLAY_PYTHON");
        if (!string.IsNullOrWhiteSpace(explicitPython)) return explicitPython;

        var portableRoot = Environment.GetEnvironmentVariable("SLAY_PORTABLE_ROOT");
        if (!string.IsNullOrWhiteSpace(portableRoot))
        {
            var configured = Path.Combine(portableRoot, "Runtime", "Python", "python.exe");
            if (File.Exists(configured)) return Path.GetFullPath(configured);
        }

        var bundled = Path.Combine(root, "runtime", "Runtime", "Python", "python.exe");
        if (File.Exists(bundled)) return bundled;

        var localVenv = Path.Combine(root, ".venv", "Scripts", "python.exe");
        return File.Exists(localVenv) ? localVenv : "python";
    }

    /// <summary>server/：exe 旁边那份（发布时复制过去），否则沿可执行文件所在目录向上找。</summary>
    private static string? FindServerDir()
    {
        // 单文件发布会解包到临时目录，从实际启动的 EXE 找仓库。
        var baseDir = Path.GetDirectoryName(Environment.ProcessPath) ?? AppContext.BaseDirectory;
        if (string.Equals(Path.GetFileNameWithoutExtension(Environment.ProcessPath), "dotnet", StringComparison.OrdinalIgnoreCase))
            baseDir = AppContext.BaseDirectory;
        string? bundledServer = null;
        for (var dir = new DirectoryInfo(baseDir); dir is not null; dir = dir.Parent)
        {
            var candidate = Path.Combine(dir.FullName, "server");
            if (!File.Exists(Path.Combine(candidate, "slay_web", "__main__.py"))) continue;
            if (File.Exists(Path.Combine(dir.FullName, "apps", "host", "Launcher.csproj"))) return candidate;
            bundledServer ??= candidate;
        }
        return bundledServer;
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
            if (!CanListen(port)) continue;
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
            const string bootstrap = "import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); runpy.run_module('slay_web', run_name='__main__', alter_sys=True)";
            foreach (var arg in new[] { "-X", "utf8", "-c", bootstrap, options.ServerDir, "--port", port.ToString(), "--parent-stdin" })
                info.ArgumentList.Add(arg);
            if (options.Fixtures) info.ArgumentList.Add("--fixtures");
            var process = Process.Start(info) ?? throw new InvalidOperationException("无法启动后端进程。");
            process.OutputDataReceived += (_, e) => Log("out", e.Data);
            process.ErrorDataReceived += (_, e) => Log("err", e.Data);
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
            if (WaitHealthy(url, process)) return new LauncherServer(process, url);
            var exited = process.HasExited;
            if (exited) process.WaitForExit();
            var exitCode = exited ? process.ExitCode : (int?)null;
            try { if (!exited) process.Kill(entireProcessTree: true); }
            catch (InvalidOperationException) { }
            finally { process.Dispose(); }

            if (exited && !CanListen(port)) continue;
            var detail = exitCode is int code ? $"后端退出（代码 {code}）" : "后端启动超时";
            throw new InvalidOperationException($"{detail}。解释器：{options.Python}。日志：{LogFile}");
        }
        throw new InvalidOperationException($"端口 {first}–{first + 19} 均已占用。");
    }

    private static bool CanListen(int port)
    {
        var listener = new TcpListener(IPAddress.Loopback, port);
        try { listener.Start(); return true; }
        catch (SocketException) { return false; }
        finally { listener.Stop(); }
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

    private static string LogFile => Path.Combine(Path.GetTempPath(), "star-spire", "host.log");

    public static void Log(string kind, string? line)
    {
        if (line is null) return;
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(LogFile)!);
            File.AppendAllText(LogFile, $"{DateTime.Now:HH:mm:ss} {kind} {line}\n");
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
