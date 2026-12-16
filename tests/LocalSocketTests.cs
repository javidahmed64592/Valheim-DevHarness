using System;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Threading;

using DevHarness.Session;

using Xunit;

namespace DevHarness.Tests;

/// <summary>Games on this computer play together through these instead of Steam.</summary>
public sealed class LocalSocketTests : IDisposable
{
    private readonly LocalSocket _host;

    public LocalSocketTests()
    {
        _host = LocalSocket.Listen(0, _ => "DevHarness_Second");
    }

    public void Dispose()
    {
        _host.Dispose();
    }

    [Fact]
    public void NobodyIsThereAtFirst()
    {
        Assert.Null(_host.Accept());
        Assert.True(_host.IsHost());
        Assert.False(_host.IsConnected());
    }

    [Fact]
    public void TheHostKnowsWhoItTalksTo()
    {
        (LocalSocket guest, ISocket peer) = Connect();

        Assert.Equal("DevHarness_Second", peer.GetHostName());
        Assert.Equal("127.0.0.1", guest.GetHostName());
        Assert.False(peer.IsHost());
    }

    [Fact]
    public void MessagesArriveWholeAndInOrder()
    {
        (LocalSocket guest, ISocket peer) = Connect();
        byte[] big = [.. Enumerable.Range(0, 3_000_000).Select(i => (byte)i)];

        guest.Send(new ZPackage([1, 2, 3]));
        guest.Send(new ZPackage(big));
        peer.Send(new ZPackage([4]));

        Assert.Equal([1, 2, 3], Next(peer));
        Assert.Equal(big, Next(peer));
        Assert.Equal([4], Next(guest));
        Assert.True(peer.GotNewData());
        Assert.False(peer.GotNewData());
        Wait(() => guest.GetSendQueueSize() == 0);
    }

    [Fact]
    public void AMessageInPiecesIsPutTogether()
    {
        using TcpClient guest = new();
        guest.Connect(IPAddress.Loopback, _host.GetHostPort());
        guest.NoDelay = true;
        ISocket peer = Accept();

        foreach (byte part in new byte[] { 2, 0, 0, 0, 7, 8 })
        {
            guest.GetStream().WriteByte(part);
            Thread.Sleep(5);
        }

        Assert.Equal([7, 8], Next(peer));
    }

    [Fact]
    public void WhatWasSentBeforeHangingUpStillArrives()
    {
        (LocalSocket guest, ISocket peer) = Connect();

        guest.Send(new ZPackage([9]));
        guest.Close();

        Assert.False(guest.IsConnected());
        Assert.Equal([9], Next(peer));
        Wait(() => !peer.IsConnected());
    }

    [Fact]
    public void AMessageThatMakesNoSenseHangsUp()
    {
        using TcpClient guest = new();
        guest.Connect(IPAddress.Loopback, _host.GetHostPort());
        ISocket peer = Accept();

        guest.GetStream().Write([255, 255, 255, 255], 0, 4);

        Wait(() => !peer.IsConnected());
    }

    private (LocalSocket Guest, ISocket Peer) Connect()
    {
        return (LocalSocket.Connect(_host.GetHostPort()), Accept());
    }

    private ISocket Accept()
    {
        ISocket peer = null;
        Wait(() => (peer = _host.Accept()) != null);
        return peer;
    }

    private static byte[] Next(ISocket socket)
    {
        ZPackage package = null;
        Wait(() => (package = socket.Recv()) != null);
        return package.GetArray();
    }

    private static void Wait(Func<bool> ready)
    {
        Assert.True(SpinWait.SpinUntil(ready, TimeSpan.FromSeconds(10)));
    }
}
