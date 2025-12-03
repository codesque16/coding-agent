import { useAtom } from 'jotai';
import { filesAtom, activeFileAtom, sandboxIdAtom } from '../../stores/projectStore';
import { File, Folder, ChevronRight, ChevronDown } from 'lucide-react';
import { useState, useMemo } from 'react';
import { buildFileTree, TreeNode } from '../../utils/fileTreeUtils';

interface FileTreeNodeProps {
    node: TreeNode;
    depth: number;
    activeFile: string | null;
    onFileClick: (path: string) => void;
}

function FileTreeNode({ node, depth, activeFile, onFileClick }: FileTreeNodeProps) {
    const [isExpanded, setIsExpanded] = useState(false);

    const handleClick = () => {
        if (node.type === 'folder') {
            setIsExpanded(!isExpanded);
        } else {
            onFileClick(node.path);
        }
    };

    const isActive = node.type === 'file' && activeFile === node.path;
    // const paddingLeft = `${depth * 12 + 12}px`;

    return (
        <div>
            <div
                onClick={handleClick}
                className={`flex items-center gap-1.5 py-1 px-2 cursor-pointer hover:bg-muted/50 transition-colors ${isActive ? 'bg-accent/20 text-accent' : ''
                    }`}
                style={{ paddingLeft: `${depth * 12 + 8}px` }}
            >
                {node.type === 'folder' && (
                    <span className="flex-shrink-0">
                        {isExpanded ? (
                            <ChevronDown className="w-3 h-3 text-muted-foreground" />
                        ) : (
                            <ChevronRight className="w-3 h-3 text-muted-foreground" />
                        )}
                    </span>
                )}
                {node.type === 'file' ? (
                    <File className="w-3 h-3 text-muted-foreground flex-shrink-0" />
                ) : (
                    <Folder className="w-3 h-3 text-accent flex-shrink-0" />
                )}
                <span className="text-xs truncate">{node.name}</span>
            </div>

            {node.type === 'folder' && isExpanded && node.children && (
                <div>
                    {node.children.map((child) => (
                        <FileTreeNode
                            key={child.path}
                            node={child}
                            depth={depth + 1}
                            activeFile={activeFile}
                            onFileClick={onFileClick}
                        />
                    ))}
                </div>
            )}
        </div>
    );
}

export function FileTree() {
    const [files] = useAtom(filesAtom);
    const [activeFile, setActiveFile] = useAtom(activeFileAtom);
    const [sandboxId] = useAtom(sandboxIdAtom);

    const fileTree = useMemo(() => {
        if (!files) return [];
        return buildFileTree(Object.keys(files));
    }, [files]);

    return (
        <div className="h-full bg-sidebar text-foreground flex flex-col border-r border-border">
            <div className="p-3 border-b border-border">
                <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wider flex items-center gap-2">
                    <span className="text-accent">📂</span> Explorer
                </div>
                {sandboxId && (
                    <div className="mt-2 text-xs text-muted-foreground font-mono">
                        <span className="opacity-60">Sandbox:</span>{' '}
                        <span className="text-accent">{sandboxId.slice(0, 12)}</span>
                    </div>
                )}
            </div>
            <div className="flex-1 overflow-y-auto py-2">
                {Object.keys(files).length === 0 ? (
                    <div className="p-4 text-sm text-muted-foreground italic text-center">
                        No files generated yet
                    </div>
                ) : (
                    <div className="space-y-0.5">
                        {fileTree.map((node) => (
                            <FileTreeNode
                                key={node.path}
                                node={node}
                                depth={0}
                                activeFile={activeFile}
                                onFileClick={setActiveFile}
                            />
                        ))}
                    </div>
                )}
            </div>
        </div>
    );
}
