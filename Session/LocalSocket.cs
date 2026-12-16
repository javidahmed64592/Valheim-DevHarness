using System;
using System.Collections.Concurrent;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Threading;

namespace DevHarness.Session;

/// <summary>
/// A connection between two games on this computer, in place of Steam's. The game still has a socket class like this,
/// but no longer finishes connecting it, and it fails when a message arrives in pieces.
/// </summary>
internal sealed class LocalSocket : ISocket
{
    /// <summary>The longest message the game's own sockets take.</summary>
    private const int LongestMessage = 10 * 1024 * 1024;

    private readonly TcpListener _listener;
    private readonly TcpClient _connection;
    private readonly Func<LocalSocket, string> _hostName;
    private readonly ConcurrentQueue<ZPackage> _received = new();
    private readonly BlockingCollection<byte[]> _unsent = [];
    private int _unsentBytes;
    private int _sentBytes;
    private int _receivedBytes;
    private volatile bool _gotData;
    private volatile bool _hungUp;
    private volatile bool _closed;

    private LocalSocket(TcpListener listener, Func<LocalSocket, string> hostName)
    {
        _listener = listener;
        _hostName = hostName;
    }

    private LocalSocket(TcpClient connection, Func<LocalSocket, string> hostName)
    {
        _connection = connection;
        _connection.NoDelay = true;
        _hostName = hostName;
        new Thread(Receive) { IsBackground = true, Name = "DevHarness receiver" }.Start();
        new Thread(Send) { IsBackground = true, Name = "DevHarness sender" }.Start();
    }

    /// <summary>Waits for other games. <paramref name="hostName"/> says who a connection is with.</summary>
    /// <exception cref="SocketException">The port is taken.</exception>
    public static LocalSocket Listen(int port, Func<LocalSocket, string> hostName)
    {
        TcpListener listener = new(IPAddress.Loopback, port);
        listener.Start();
        return new LocalSocket(listener, hostName);
    }

    /// <summary>Connects to a game that waits for others.</summary>
    /// <exception cref="SocketException">Nothing listens on the port.</exception>
    public static LocalSocket Connect(int port)
    {
        TcpClient connection = new(AddressFamily.InterNetwork);
        connection.Connect(IPAddress.Loopback, port);
        return new LocalSocket(connection, _ => IPAddress.Loopback.ToString());
    }

    public ISocket Accept()
    {
        return _listener != null && !_closed && _listener.Pending() ? new LocalSocket(_listener.AcceptTcpClient(), _hostName) : null;
    }

    /// <summary>Whether it's open, or the other side hung up but there's something left to read.</summary>
    public bool IsConnected()
    {
        return _connection != null && !_closed && (!_hungUp || !_received.IsEmpty);
    }

    public void Send(ZPackage pkg)
    {
        if (pkg.Size() == 0 || !IsConnected())
        {
            return;
        }

        byte[] content = pkg.GetArray();
        byte[] message = new byte[sizeof(int) + content.Length];
        BitConverter.GetBytes(content.Length).CopyTo(message, 0);
        content.CopyTo(message, sizeof(int));
        _ = Interlocked.Add(ref _unsentBytes, message.Length);
        _unsent.Add(message);
    }

    public ZPackage Recv()
    {
        return _received.TryDequeue(out ZPackage package) ? package : null;
    }

    /// <summary>Hangs up, after sending what's waiting.</summary>
    public void Close()
    {
        if (_closed)
        {
            return;
        }

        _closed = true;
        _listener?.Stop();
        _unsent.CompleteAdding();
    }

    public void Dispose()
    {
        Close();
    }

    public int GetSendQueueSize()
    {
        return Volatile.Read(ref _unsentBytes);
    }

    public bool GotNewData()
    {
        bool got = _gotData;
        _gotData = false;
        return got;
    }

    public bool IsHost()
    {
        return _listener != null;
    }

    public int GetHostPort()
    {
        return _listener != null ? ((IPEndPoint)_listener.LocalEndpoint).Port : 0;
    }

    public string GetHostName()
    {
        return _hostName(this);
    }

    public string GetEndPointString()
    {
        return _hostName(this);
    }

    public void GetAndResetStats(out int totalSent, out int totalRecv)
    {
        totalSent = Interlocked.Exchange(ref _sentBytes, 0);
        totalRecv = Interlocked.Exchange(ref _receivedBytes, 0);
    }

    public void GetConnectionQuality(out float localQuality, out float remoteQuality, out int ping, out float outByteSec, out float inByteSec)
    {
        localQuality = 1f;
        remoteQuality = 1f;
        ping = 0;
        outByteSec = 0f;
        inByteSec = 0f;
    }

    public int GetCurrentSendRate()
    {
        return 0;
    }

    public bool Flush()
    {
        return true;
    }

    public void VersionMatch()
    {
        // Only Steam's sockets do something with it.
    }

    private void Receive()
    {
        try
        {
            using BinaryReader reader = new(_connection.GetStream());
            while (!_closed)
            {
                int length = reader.ReadInt32();
                if (length is <= 0 or > LongestMessage)
                {
                    break;
                }

                byte[] content = reader.ReadBytes(length);
                if (content.Length < length)
                {
                    break;
                }

                _ = Interlocked.Add(ref _receivedBytes, length);
                _received.Enqueue(new ZPackage(content));
                _gotData = true;
            }
        }
        catch (Exception e) when (e is IOException or ObjectDisposedException or InvalidOperationException)
        {
            // Either side hung up.
        }

        _hungUp = true;
    }

    private void Send()
    {
        try
        {
            NetworkStream stream = _connection.GetStream();
            foreach (byte[] message in _unsent.GetConsumingEnumerable())
            {
                stream.Write(message, 0, message.Length);
                _ = Interlocked.Add(ref _unsentBytes, -message.Length);
                _ = Interlocked.Add(ref _sentBytes, message.Length);
            }
        }
        catch (Exception e) when (e is IOException or ObjectDisposedException or InvalidOperationException)
        {
            _hungUp = true;
        }
        finally
        {
            _connection.Close();
        }
    }
}
