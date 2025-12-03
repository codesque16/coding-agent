import { Terminal, CheckIcon, XIcon, LoaderIcon } from 'lucide-react';
import type { ShellCommand } from '../../stores/chatStore';

interface TerminalBlockProps {
    command: ShellCommand;
}

export function TerminalBlock({ command }: TerminalBlockProps) {
    const { command: cmd, output, exitCode, status } = command;

    return (
        <div className="bg-black/90 rounded-md overflow-hidden text-sm font-mono border border-white/10">
            {/* Command Header */}
            <div className="flex items-center gap-2 px-4 py-2 bg-black/50 border-b border-white/10">
                <Terminal className="w-4 h-4 text-green-400 flex-shrink-0" />
                <span className="text-white flex-1 break-all">{cmd}</span>

                {status === 'running' && (
                    <span className="flex items-center gap-1 text-yellow-400 flex-shrink-0">
                        <LoaderIcon className="w-3 h-3 animate-spin" />
                        Running...
                    </span>
                )}
                {status === 'success' && (
                    <span className="flex items-center gap-1 text-green-400 flex-shrink-0">
                        <CheckIcon className="w-3 h-3" />
                        Success
                    </span>
                )}
                {status === 'error' && (
                    <span className="flex items-center gap-1 text-red-400 flex-shrink-0">
                        <XIcon className="w-3 h-3" />
                        Exit {exitCode}
                    </span>
                )}
            </div>

            {/* Output */}
            {output && (
                <div className="px-4 py-2 text-gray-300 max-h-48 overflow-y-auto">
                    <pre className="whitespace-pre-wrap text-xs">{output}</pre>
                </div>
            )}
        </div>
    );
}
