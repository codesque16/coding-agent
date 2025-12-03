import { FileText, List } from 'lucide-react';
import type { ToolExecution } from '../../stores/chatStore';
import { TerminalBlock } from './TerminalBlock';
import { FileOperationCard } from './FileOperationCard';

interface ToolBlockProps {
    tool: ToolExecution;
}

export function ToolBlock({ tool }: ToolBlockProps) {
    if (tool.tool === 'ExecuteBash') {
        return <TerminalBlock command={{
            command: tool.params.command,
            output: tool.output,
            status: tool.status,
            exitCode: tool.status === 'error' ? 1 : 0
        }} />;
    }

    if (tool.tool === 'CreateFile' || tool.tool === 'UpdateFile' || tool.tool === 'DeleteFile') {
        const action = tool.tool === 'CreateFile' ? 'create' : tool.tool === 'UpdateFile' ? 'modify' : 'delete';
        return <FileOperationCard operation={{
            action,
            path: tool.params.path,
            status: tool.status === 'running' ? 'editing' : 'edited'
        }} />;
    }

    // Handle ReadFile and ListFiles
    if (tool.tool === 'ReadFile' || tool.tool === 'ListFiles') {
        return (
            <div className="bg-muted/30 rounded-md border border-border/50 overflow-hidden text-sm my-2">
                <div className="flex items-center gap-2 px-3 py-2 bg-muted/50 border-b border-border/50">
                    {tool.tool === 'ReadFile' ? <FileText className="w-4 h-4 text-blue-400" /> : <List className="w-4 h-4 text-purple-400" />}
                    <span className="font-medium text-foreground">{tool.tool}</span>
                    <code className="text-xs text-muted-foreground bg-muted px-1 rounded">{tool.params.path}</code>
                    {tool.status === 'running' && <span className="text-xs text-yellow-500 ml-auto">Running...</span>}
                </div>
                {tool.output && (
                    <div className="p-3 bg-black/90 text-gray-300 font-mono text-xs overflow-x-auto max-h-64">
                        <pre>{tool.output}</pre>
                    </div>
                )}
            </div>
        );
    }

    return null;
}
