import { useState, useRef, useEffect } from 'react';
import { useAtomValue, useSetAtom } from 'jotai';
import { messagesAtom, isGeneratingAtom } from '../../stores/chatStore';
import { filesAtom, sandboxIdAtom, previewUrlAtom } from '../../stores/projectStore';
import { useGeneration } from '../../hooks/useGeneration';
import { Send, Loader2, Trash2 } from 'lucide-react';
import { FileOperationCard } from './FileOperationCard';
import { TerminalBlock } from './TerminalBlock';
import { ToolBlock } from './ToolBlock';

export function ChatPanel() {
    const messages = useAtomValue(messagesAtom);
    const isGenerating = useAtomValue(isGeneratingAtom);
    const setMessages = useSetAtom(messagesAtom);
    const setFiles = useSetAtom(filesAtom);
    const setSandboxId = useSetAtom(sandboxIdAtom);
    const setPreviewUrl = useSetAtom(previewUrlAtom);
    const { generate } = useGeneration();
    const [input, setInput] = useState('');
    const messagesEndRef = useRef<HTMLDivElement>(null);

    const scrollToBottom = () => {
        messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    };

    useEffect(() => {
        scrollToBottom();
    }, [messages]);

    const handleSubmit = (e: React.FormEvent) => {
        e.preventDefault();
        if (!input.trim() || isGenerating) return;

        generate(input);
        setInput('');
    };

    const handleClearChat = () => {
        if (confirm('Clear all chat history and sandbox connection?')) {
            setMessages([]);
            setFiles({});
            setSandboxId(null);
            setPreviewUrl(null);
            // Clear localStorage (only messages, sandboxId, previewUrl - files are not persisted)
            localStorage.removeItem('lovable-messages');
            localStorage.removeItem('lovable-sandboxId');
            localStorage.removeItem('lovable-previewUrl');
        }
    };

    return (
        <div className="flex flex-col h-full bg-sidebar border-r border-border">
            {/* Header with clear button */}
            <div className="p-3 border-b border-border flex items-center justify-between">
                <h2 className="text-sm font-semibold">Chat</h2>
                {messages.length > 0 && (
                    <button
                        onClick={handleClearChat}
                        className="p-1.5 hover:bg-muted rounded-md transition-colors"
                        title="Clear chat"
                    >
                        <Trash2 size={14} className="text-muted-foreground hover:text-destructive" />
                    </button>
                )}
            </div>
            <div className="flex-1 overflow-y-auto p-4 space-y-6">
                {messages.map((msg, idx) => (
                    <div
                        key={idx}
                        className={`flex flex-col ${msg.role === 'user' ? 'items-end' : 'items-start'}`}
                    >
                        {msg.role === 'user' ? (
                            <div className="max-w-[85%] rounded-2xl px-4 py-3 text-sm shadow-sm bg-accent text-accent-foreground rounded-br-sm">
                                <pre className="whitespace-pre-wrap font-sans leading-relaxed">{msg.content}</pre>
                            </div>
                        ) : (
                            <div className="max-w-[85%] space-y-3">
                                {/* Plan/Content */}
                                {msg.content && (
                                    <div className="rounded-2xl px-4 py-3 text-sm shadow-sm bg-muted text-foreground border border-border rounded-bl-sm">
                                        <pre className="whitespace-pre-wrap font-sans leading-relaxed">{msg.content}</pre>
                                    </div>
                                )}

                                {/* Tools */}
                                {msg.tools && msg.tools.length > 0 && (
                                    <div className="space-y-2">
                                        {msg.tools.map((tool, i) => (
                                            <ToolBlock key={i} tool={tool} />
                                        ))}
                                    </div>
                                )}

                                {/* Legacy File Operations */}
                                {msg.fileOperations && msg.fileOperations.length > 0 && (
                                    <div className="space-y-1">
                                        {msg.fileOperations.map((op, i) => (
                                            <FileOperationCard key={i} operation={op} />
                                        ))}
                                    </div>
                                )}

                                {/* Legacy Shell Commands */}
                                {msg.shellCommands && msg.shellCommands.length > 0 && (
                                    <div className="space-y-2">
                                        {msg.shellCommands.map((cmd, i) => (
                                            <TerminalBlock key={i} command={cmd} />
                                        ))}
                                    </div>
                                )}
                            </div>
                        )}
                    </div>
                ))}
                <div ref={messagesEndRef} />
            </div>

            <form onSubmit={handleSubmit} className="p-4 border-t border-border bg-sidebar/50 backdrop-blur-sm">
                <div className="relative group">
                    <textarea
                        value={input}
                        onChange={(e) => setInput(e.target.value)}
                        placeholder="Describe your app..."
                        className="w-full bg-input text-foreground border border-border rounded-xl pl-4 pr-12 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-accent/50 focus:border-accent transition-all resize-none placeholder:text-muted-foreground shadow-sm group-hover:border-accent/50"
                        rows={3}
                        onKeyDown={(e) => {
                            if (e.key === 'Enter' && !e.shiftKey) {
                                e.preventDefault();
                                handleSubmit(e);
                            }
                        }}
                    />
                    <button
                        type="submit"
                        disabled={!input.trim() || isGenerating}
                        className="absolute right-3 bottom-3 p-2 bg-accent text-accent-foreground rounded-lg hover:bg-accent/90 disabled:opacity-50 disabled:cursor-not-allowed transition-all shadow-sm"
                    >
                        {isGenerating ? <Loader2 className="animate-spin" size={16} /> : <Send size={16} />}
                    </button>
                </div>
            </form>
        </div >
    );
}
