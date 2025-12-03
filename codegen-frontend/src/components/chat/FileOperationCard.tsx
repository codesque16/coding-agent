import { FileIcon, FileEditIcon, Trash2Icon, CheckIcon } from 'lucide-react';
import type { FileOperation } from '../../stores/chatStore';

interface FileOperationCardProps {
    operation: FileOperation;
}

export function FileOperationCard({ operation }: FileOperationCardProps) {
    const { action, path, status } = operation;

    const icon = action === 'create' ? FileIcon : action === 'modify' ? FileEditIcon : Trash2Icon;
    const Icon = icon;
    const actionText = action === 'create' ? 'Created' : action === 'modify' ? 'Edited' : 'Deleted';
    const displayText = status === 'editing' ? 'Editing' : actionText;

    return (
        <div className="flex items-center gap-2 px-3 py-2 bg-muted/50 rounded-md text-sm border border-border/50">
            <Icon className="w-4 h-4 text-muted-foreground flex-shrink-0" />
            <span className={status === 'editing' ? 'text-muted-foreground' : 'text-foreground'}>
                {displayText}
            </span>
            <code className="text-accent font-mono text-xs">{path}</code>
            {status === 'edited' && (
                <CheckIcon className="w-4 h-4 text-green-500 ml-auto flex-shrink-0" />
            )}
        </div>
    );
}
