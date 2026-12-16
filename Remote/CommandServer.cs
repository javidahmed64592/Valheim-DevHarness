using System;
using System.Collections.Concurrent;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;

using DevHarness.Session;

namespace DevHarness.Remote;

/// <summary>
/// Listens for the runner on this computer only. Connections are read on their own threads, but the commands run on
/// the game's main thread, one after the other, where Unity allows them.
/// </summary>
internal sealed class CommandServer : IDisposable
{
    private readonly string _token;
    private readonly Commands _commands;
    private readonly TcpListener _listener;
    private readonly ConcurrentQueue<(Request Request, Action<string> Answer)> _waiting = new();
    private volatile bool _stopped;

    public CommandServer(SessionOptions options, Commands commands)
    {
        _token = options.Token;
        _commands = commands;
        _listener = new TcpListener(IPAddress.Loopback, options.Port);
        _listener.Start();
        new Thread(Accept) { IsBackground = true, Name = "DevHarness listener" }.Start();
    }

    /// <summary>Every frame: runs the commands that came in.</summary>
    public void Update()
    {
        while (_waiting.TryDequeue(out (Request Request, Action<string> Answer) next))
        {
            string answer;
            try
            {
                answer = Request.Answer(next.Request.Id, _commands.Run(next.Request));
            }
            catch (Exception e)
            {
                answer = Request.Refuse(next.Request.Id, e is CommandException ? e.Message : e.ToString());
            }

            next.Answer(answer);
        }
    }

    public void Dispose()
    {
        _stopped = true;
        _listener.Stop();
    }

    private void Accept()
    {
        while (!_stopped)
        {
            try
            {
                TcpClient client = _listener.AcceptTcpClient();
                new Thread(() => Read(client)) { IsBackground = true, Name = "DevHarness connection" }.Start();
            }
            catch (Exception e) when (e is SocketException or ObjectDisposedException or InvalidOperationException)
            {
                // Stopped, or a connection that failed before it was accepted.
            }
        }
    }

    private void Read(TcpClient client)
    {
        try
        {
            using (client)
            using (StreamReader reader = new(client.GetStream(), new UTF8Encoding(false)))
            using (StreamWriter writer = new(client.GetStream(), new UTF8Encoding(false)) { AutoFlush = true, NewLine = "\n" })
            {
                void Answer(string line)
                {
                    try
                    {
                        lock (writer)
                        {
                            writer.WriteLine(line);
                        }
                    }
                    catch (Exception e) when (e is IOException or ObjectDisposedException)
                    {
                        // The runner hung up before its answer was ready.
                    }
                }

                while (reader.ReadLine() is { } line)
                {
                    if (Request.TryParse(line, _token, out Request request, out string problem))
                    {
                        _waiting.Enqueue((request, Answer));
                    }
                    else
                    {
                        Answer(Request.Refuse(0, problem));
                        return;
                    }
                }
            }
        }
        catch (Exception e) when (e is IOException or ObjectDisposedException)
        {
            // The runner hung up.
        }
    }
}
