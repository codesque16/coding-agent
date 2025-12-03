import Editor from '@monaco-editor/react';
import { useAtom } from 'jotai';
import { filesAtom, activeFileAtom, sandboxIdAtom } from '../../stores/projectStore';
import { isGeneratingAtom } from '../../stores/chatStore';
import { Save, CheckCircle } from 'lucide-react';
import { useState, useEffect } from 'react';

export function CodeEditor() {
    const [files, setFiles] = useAtom(filesAtom);
    const [activeFile] = useAtom(activeFileAtom);
    const [sandboxId] = useAtom(sandboxIdAtom);
    const [isGenerating] = useAtom(isGeneratingAtom);
    const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false);
    const [isSaving, setIsSaving] = useState(false);
    const [justSaved, setJustSaved] = useState(false);

    const content = activeFile ? files[activeFile] || '' : '';

    // Reset unsaved changes when switching files
    useEffect(() => {
        setHasUnsavedChanges(false);
        setJustSaved(false);
    }, [activeFile]);

    const handleChange = (value: string | undefined) => {
        if (activeFile && !isGenerating && value !== undefined) {
            setFiles((prev) => ({
                ...prev,
                [activeFile]: value,
            }));
            setHasUnsavedChanges(true);
            setJustSaved(false);
        }
    };

    const handleSave = async () => {
        if (!activeFile || !sandboxId || !hasUnsavedChanges) return;

        setIsSaving(true);
        try {
            const apiUrl = import.meta.env.VITE_API_URL?.replace('ws://', 'http://').replace('wss://', 'https://') || 'http://localhost:8000';
            const response = await fetch(`${apiUrl}/api/sandbox/${sandboxId}/files`, {
                method: 'PUT',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    path: activeFile,
                    content: files[activeFile],
                }),
            });

            if (!response.ok) {
                throw new Error(`Failed to save file: ${response.status}`);
            }

            setHasUnsavedChanges(false);
            setJustSaved(true);
            
            // Hide "Just saved" indicator after 2 seconds
            setTimeout(() => setJustSaved(false), 2000);
        } catch (error) {
            console.error('Error saving file:', error);
            alert('Failed to save file. See console for details.');
        } finally {
            setIsSaving(false);
        }
    };

    // Keyboard shortcut: Cmd+S / Ctrl+S
    useEffect(() => {
        const handleKeyDown = (e: KeyboardEvent) => {
            if ((e.metaKey || e.ctrlKey) && e.key === 's') {
                e.preventDefault();
                handleSave();
            }
        };

        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [activeFile, sandboxId, hasUnsavedChanges, files]);

    if (!activeFile) {
        return (
            <div className="flex items-center justify-center h-full text-muted-foreground bg-background">
                Select a file to edit
            </div>
        );
    }

    return (
        <div className="h-full flex flex-col bg-background">
            {/* Header with Save Button */}
            <div className="flex items-center justify-between px-4 py-2 border-b border-border bg-sidebar">
                <div className="flex items-center gap-2">
                    <span className="text-sm font-mono text-foreground">{activeFile}</span>
                    {hasUnsavedChanges && <span className="text-xs text-yellow-500">● unsaved</span>}
                </div>
                <button
                    onClick={handleSave}
                    disabled={!hasUnsavedChanges || isSaving || isGenerating}
                    className="flex items-center gap-2 px-3 py-1.5 text-xs font-medium rounded-md
                             bg-primary text-primary-foreground hover:bg-primary/90
                             disabled:opacity-50 disabled:cursor-not-allowed
                             transition-colors"
                >
                    {justSaved ? (
                        <>
                            <CheckCircle className="w-3.5 h-3.5" />
                            Saved
                        </>
                    ) : (
                        <>
                            <Save className="w-3.5 h-3.5" />
                            {isSaving ? 'Saving...' : 'Save'}
                        </>
                    )}
                </button>
            </div>

            {/* Editor */}
            <div className="flex-1">
                <Editor
                    height="100%"
                    defaultLanguage="typescript"
                    path={activeFile}
                    value={content}
                    onChange={handleChange}
                    theme="vs-dark"
                    options={{
                        readOnly: isGenerating,
                        minimap: { enabled: false },
                        fontSize: 14,
                        automaticLayout: true,
                    }}
                />
            </div>
        </div>
    );
}
