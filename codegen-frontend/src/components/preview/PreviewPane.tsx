import { useAtomValue } from 'jotai';
import { previewUrlAtom } from '../../stores/projectStore';
import { isGeneratingAtom } from '../../stores/chatStore';
import { RefreshCw } from 'lucide-react';

export function PreviewPane() {
    const previewUrl = useAtomValue(previewUrlAtom);
    const isGenerating = useAtomValue(isGeneratingAtom);

    if (!previewUrl) {
        return (
            <div className="flex flex-col items-center justify-center h-full bg-background text-muted-foreground">
                <div className="text-lg mb-2 font-medium text-foreground">No Preview Available</div>
                <div className="text-sm">
                    {isGenerating
                        ? 'Generating your app...'
                        : 'Enter a prompt to generate your app'}
                </div>
            </div>
        );
    }

    return (
        <div className="h-full flex flex-col bg-white">
            <div className="flex items-center gap-2 px-3 py-2 bg-muted border-b border-border">
                <button
                    className="p-1.5 hover:bg-background rounded-md text-muted-foreground hover:text-foreground transition-colors"
                    onClick={() => {
                        const iframe = document.getElementById('preview-iframe') as HTMLIFrameElement;
                        iframe?.contentWindow?.location.reload();
                    }}
                    title="Refresh Preview"
                >
                    <RefreshCw size={14} />
                </button>
                <div className="flex-1 px-3 py-1.5 bg-background border border-border rounded-md text-xs text-muted-foreground font-mono truncate flex items-center gap-2">
                    <div className="w-2 h-2 rounded-full bg-green-500 animate-pulse" />
                    {previewUrl}
                </div>
            </div>

            <iframe
                id="preview-iframe"
                src={previewUrl}
                className="flex-1 w-full border-none bg-white"
                sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-modals"
            />
        </div>
    );
}
