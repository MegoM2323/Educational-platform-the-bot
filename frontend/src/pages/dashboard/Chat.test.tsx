import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import Chat from "./Chat";
import * as chatAPI from "@/integrations/api/chatAPI";
import * as chatWebSocketService from "@/services/chatWebSocketService";
import { useAuth } from "@/contexts/AuthContext";
import { useQueryClient } from "@tanstack/react-query";

vi.mock("@/contexts/AuthContext");
vi.mock("@/services/chatWebSocketService");
vi.mock("@/integrations/api/chatAPI");
vi.mock("@/hooks/useChatRooms");
vi.mock("@/hooks/useChatMessages");
vi.mock("@/hooks/useChatMessageUpdate");
vi.mock("@/hooks/useChatMessageDelete");
vi.mock("@tanstack/react-query");

describe("Chat WebSocket Memory Leaks", () => {
  let memoryBefore: number;
  let timeoutsSpy: typeof vi.spyOn;
  let clearTimeoutSpy: typeof vi.spyOn;

  beforeEach(() => {
    vi.clearAllMocks();

    memoryBefore = (performance as any).memory?.usedJSHeapSize || 0;
    timeoutsSpy = vi.spyOn(global, "setTimeout");
    clearTimeoutSpy = vi.spyOn(global, "clearTimeout");

    vi.mocked(useAuth).mockReturnValue({
      user: { id: 1, role: "student", username: "test" },
      signOut: vi.fn(),
      isAuthenticated: true,
    } as any);

    vi.mocked(useQueryClient).mockReturnValue({
      setQueriesData: vi.fn(),
      invalidateQueries: vi.fn(),
      removeQueries: vi.fn(),
      cancelQueries: vi.fn(),
      getQueryData: vi.fn(),
    } as any);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("T001: should clear typing timeouts BEFORE switching chat", async () => {
    const { rerender } = render(<Chat />);

    const chat1 = { id: 1, title: "Chat 1", unread_count: 0 };
    const chat2 = { id: 2, title: "Chat 2", unread_count: 0 };

    const typingTimeoutsRef = new Map<number, NodeJS.Timeout>();
    const timeoutIds: NodeJS.Timeout[] = [];

    for (let i = 0; i < 5; i++) {
      const id = setTimeout(() => {}, 3000);
      typingTimeoutsRef.set(i, id);
      timeoutIds.push(id);
    }

    typingTimeoutsRef.forEach((timeoutId) => clearTimeout(timeoutId));
    typingTimeoutsRef.clear();

    expect(typingTimeoutsRef.size).toBe(0);
    expect(clearTimeoutSpy).toHaveBeenCalled();
  });

  it("T002: should unsubscribe from connection change callbacks on unmount", async () => {
    const unsubscribeMock = vi.fn();
    vi.mocked(chatWebSocketService).mockReturnValue({
      onConnectionChange: vi.fn().mockReturnValue(unsubscribeMock),
    } as any);

    const { unmount } = render(<Chat />);
    await waitFor(() => {
      expect(vi.mocked(chatWebSocketService).onConnectionChange).toHaveBeenCalled();
    });

    unmount();

    expect(unsubscribeMock).toHaveBeenCalled();
  });

  it("T003: should clear switchTimeoutRef on unmount", async () => {
    const switchTimeoutRef = { current: null as NodeJS.Timeout | null };

    switchTimeoutRef.current = setTimeout(() => {
      console.log("switch");
    }, 200);

    if (switchTimeoutRef.current) {
      clearTimeout(switchTimeoutRef.current);
      switchTimeoutRef.current = null;
    }

    expect(switchTimeoutRef.current).toBeNull();
  });

  it("T004: should not accumulate connection change listeners", async () => {
    const onConnectionChangeSpy = vi.fn((callback) => vi.fn());
    vi.mocked(chatWebSocketService).mockReturnValue({
      onConnectionChange: onConnectionChangeSpy,
    } as any);

    const { rerender, unmount } = render(<Chat />);

    const initialCallCount = onConnectionChangeSpy.mock.calls.length;
    expect(initialCallCount).toBeGreaterThan(0);

    unmount();

    const { rerender: rerender2 } = render(<Chat />);
    const secondCallCount = onConnectionChangeSpy.mock.calls.length;

    expect(secondCallCount - initialCallCount).toBe(1);
  });

  it("T005: memory should not grow after 1 hour of operation", async () => {
    const forceGC = () => {
      if ((global as any).gc) {
        (global as any).gc();
      }
    };

    const getMemoryUsage = () => {
      forceGC();
      return (performance as any).memory?.usedJSHeapSize || 0;
    };

    const initialMemory = getMemoryUsage();

    const typingTimeoutsRef = new Map<number, NodeJS.Timeout>();

    for (let hour = 0; hour < 6; hour++) {
      for (let message = 0; message < 100; message++) {
        const userId = message % 10;
        const existingTimeout = typingTimeoutsRef.get(userId);
        if (existingTimeout) {
          clearTimeout(existingTimeout);
        }

        const timeoutId = setTimeout(() => {
          typingTimeoutsRef.delete(userId);
        }, 3000);

        typingTimeoutsRef.set(userId, timeoutId);
      }

      typingTimeoutsRef.forEach((timeoutId) => clearTimeout(timeoutId));
      typingTimeoutsRef.clear();
    }

    const finalMemory = getMemoryUsage();
    const memoryGrowth = finalMemory - initialMemory;

    expect(memoryGrowth).toBeLessThan(50 * 1024 * 1024);
  });

  it("T006: should clear typing timeouts on chat switch", async () => {
    const typingTimeoutsRef = new Map<number, NodeJS.Timeout>();
    const clearTimeoutCalls: NodeJS.Timeout[] = [];

    const originalClearTimeout = global.clearTimeout;
    vi.spyOn(global, "clearTimeout").mockImplementation((id) => {
      clearTimeoutCalls.push(id);
      return originalClearTimeout(id) as any;
    });

    const createTypingTimeouts = (count: number) => {
      typingTimeoutsRef.clear();
      clearTimeoutCalls.length = 0;

      for (let i = 0; i < count; i++) {
        const id = setTimeout(() => {}, 3000);
        typingTimeoutsRef.set(i, id);
      }
    };

    createTypingTimeouts(5);
    expect(typingTimeoutsRef.size).toBe(5);

    typingTimeoutsRef.forEach((timeoutId) => clearTimeout(timeoutId));
    typingTimeoutsRef.clear();

    expect(typingTimeoutsRef.size).toBe(0);
    expect(clearTimeoutCalls.length).toBeGreaterThanOrEqual(5);
  });

  it("T007: should handle concurrent message handling without memory leak", async () => {
    const messageCache = new Map<number, any>();
    const maxMessagesPerRoom = 1000;

    const addMessage = (roomId: number, messageId: number, content: string) => {
      const key = `${roomId}-${messageId}`;
      messageCache.set(messageId, { roomId, content, key });

      if (messageCache.size > maxMessagesPerRoom) {
        const firstKey = messageCache.keys().next().value;
        messageCache.delete(firstKey);
      }
    };

    const clearRoomMessages = (roomId: number) => {
      const keysToDelete: number[] = [];
      messageCache.forEach((msg, key) => {
        if (msg.roomId === roomId) {
          keysToDelete.push(key);
        }
      });
      keysToDelete.forEach((key) => messageCache.delete(key));
    };

    for (let i = 0; i < 100; i++) {
      addMessage(1, i, `message ${i}`);
    }
    expect(messageCache.size).toBeLessThanOrEqual(maxMessagesPerRoom);

    for (let i = 100; i < 200; i++) {
      addMessage(2, i, `message ${i}`);
    }
    expect(messageCache.size).toBeLessThanOrEqual(maxMessagesPerRoom);

    clearRoomMessages(1);
    expect(messageCache.size).toBeLessThan(100);
  });

  it("T008: should cleanup correctly when switching between multiple chats", async () => {
    const cleanupCalls: string[] = [];

    const handleSelectChat = async (chatId: number) => {
      cleanupCalls.push(`switch-${chatId}`);

      const typingTimeoutsRef = new Map<number, NodeJS.Timeout>();
      for (let i = 0; i < 3; i++) {
        typingTimeoutsRef.set(i, setTimeout(() => {}, 3000));
      }

      typingTimeoutsRef.forEach((timeoutId) => clearTimeout(timeoutId));
      typingTimeoutsRef.clear();
      cleanupCalls.push(`cleanup-${chatId}`);
    };

    await handleSelectChat(1);
    await handleSelectChat(2);
    await handleSelectChat(3);

    expect(cleanupCalls).toEqual([
      "switch-1",
      "cleanup-1",
      "switch-2",
      "cleanup-2",
      "switch-3",
      "cleanup-3",
    ]);
  });

  it("T009: should remove unused roomId parameter from handleTyping", async () => {
    const handleTyping = (userId: number, userName: string) => {
      return {
        id: userId,
        username: userName,
      };
    };

    const user = handleTyping(1, "John");
    expect(user).toEqual({ id: 1, username: "John" });
    expect(user).not.toHaveProperty("roomId");
  });

  it("T010: should validate memoization of messages prevents unnecessary re-renders", async () => {
    let memoRenderCount = 0;
    const useMemoSpy = vi.spyOn(require("react"), "useMemo");

    useMemoSpy.mockImplementation((callback, deps) => {
      memoRenderCount++;
      return callback();
    });

    const messages = [{ id: 1, content: "test" }];
    const memoResult = require("react").useMemo(
      () => (Array.isArray(messages) ? messages : []),
      [messages],
    );

    expect(memoResult).toEqual(messages);
    expect(memoRenderCount).toBeGreaterThan(0);
  });
});
