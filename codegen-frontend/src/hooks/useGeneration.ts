import { useAtom, useSetAtom } from 'jotai';
import { useCallback, useRef, useEffect } from 'react';
import {
    filesAtom,
    previewUrlAtom,
    sandboxIdAtom
} from '../stores/projectStore';
import {
    messagesAtom,
    isGeneratingAtom
} from '../stores/chatStore';

export function useGeneration() {
    const [files, setFiles] = useAtom(filesAtom);
    const [messages, setMessages] = useAtom(messagesAtom);
    const [sandboxId, setSandboxId] = useAtom(sandboxIdAtom);
    const [_, setPreviewUrl] = useAtom(previewUrlAtom);
    const setIsGenerating = useSetAtom(isGeneratingAtom);

    const wsRef = useRef<WebSocket | null>(null);

    const fetchAllFiles = useCallback(async (sandboxId: string) => {
        const apiUrl = import.meta.env.VITE_API_URL?.replace('ws://', 'http://').replace('wss://', 'https://') || 'http://localhost:8000';
        const response = await fetch(`${apiUrl}/api/sandbox/${sandboxId}/files`);
        if (!response.ok) {
            throw new Error(`Failed to fetch files: ${response.status}`);
        }
        const data = await response.json();
        setFiles(data.files);
    }, [setFiles]);

    useEffect(() => {
        // Fetch files from sandbox on mount if sandboxId exists (from localStorage)
        // Files are NOT persisted, so we always fetch them fresh
        if (sandboxId) {
            console.log(`Reconnecting to existing sandbox: ${sandboxId}`);
            fetchAllFiles(sandboxId);
        }
    }, [sandboxId, fetchAllFiles]);

    useEffect(() => {
        // Connect to WebSocket
        const ws = new WebSocket(`${import.meta.env.VITE_API_URL || 'ws://localhost:8000'}/ws/generate`);

        ws.onopen = () => {
            console.log('Connected to WebSocket');
        };

        ws.onmessage = (event) => {
            const data = JSON.parse(event.data);

            switch (data.type) {
                case 'plan':
                    // Add plan as a new assistant message
                    setMessages((prev) => [...prev, {
                        role: 'assistant',
                        content: data.data,
                        type: 'plan'
                    }]);
                    break;

                case 'token':
                    // Append token to the last assistant message
                    setMessages((prev) => {
                        const lastMsg = prev[prev.length - 1];
                        if (lastMsg && lastMsg.role === 'assistant') {
                            return [
                                ...prev.slice(0, -1),
                                { ...lastMsg, content: lastMsg.content + data.data }
                            ];
                        } else {
                            return [...prev, { role: 'assistant', content: data.data }];
                        }
                    });
                    break;

                case 'tool_call':
                    const { tool, params } = data.data;
                    setMessages((prev) => {
                        const last = prev[prev.length - 1];
                        if (last?.role === 'assistant') {
                            return [
                                ...prev.slice(0, -1),
                                {
                                    ...last,
                                    tools: [
                                        ...(last.tools || []),
                                        { tool, params, status: 'running' }
                                    ]
                                }
                            ];
                        }
                        return prev;
                    });
                    break;

                case 'tool_result':
                    const { tool: toolName, output, status, params: resultParams } = data.data;

                    // Update files state if successful
                    if (status === 'success') {
                        if (toolName === 'CreateFile' || toolName === 'UpdateFile') {
                            setFiles((prev) => ({ ...prev, [resultParams.path]: resultParams.content }));
                        } else if (toolName === 'DeleteFile') {
                            setFiles((prev) => {
                                const next = { ...prev };
                                delete next[resultParams.path];
                                return next;
                            });
                        }
                    }

                    // Update tool status in message
                    setMessages((prev) => {
                        const last = prev[prev.length - 1];
                        if (last?.tools) {
                            const tools = [...last.tools];
                            const lastToolIndex = tools.length - 1;
                            if (lastToolIndex >= 0) {
                                const lastTool = tools[lastToolIndex];
                                if (lastTool.tool === toolName && lastTool.status === 'running') {
                                    tools[lastToolIndex] = { ...lastTool, output, status };
                                }
                            }
                            return [
                                ...prev.slice(0, -1),
                                { ...last, tools }
                            ];
                        }
                        return prev;
                    });
                    break;

                case 'sandbox_created':
                    setSandboxId(data.data.id);
                    break;

                case 'preview_ready':
                    setPreviewUrl(data.data.url);
                    break;

                case 'done':
                    setIsGenerating(false);
                    // Fetch all files from sandbox to sync Explorer
                    setSandboxId((currentId) => {
                        if (currentId) {
                            fetchAllFiles(currentId);
                        }
                        return currentId;
                    });
                    break;

                case 'error':
                    console.error('Generation error:', data.data);
                    setIsGenerating(false);
                    break;
            }
        };

        wsRef.current = ws;

        return () => {
            ws.close();
        };
    }, [setFiles, setMessages, setIsGenerating, setPreviewUrl, setSandboxId, fetchAllFiles]);

    const generate = useCallback((userMessage: string) => {
        if (!wsRef.current) return;

        // Add user message
        setMessages((prev) => [...prev, { role: 'user', content: userMessage }]);
        setIsGenerating(true);

        // Send to backend
        wsRef.current.send(JSON.stringify({
            message: userMessage,
            files: files,
            history: messages,
        }));
    }, [files, messages, setMessages, setIsGenerating]);

    return { generate };
}
