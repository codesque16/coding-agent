export interface TreeNode {
    name: string;
    path: string;
    type: 'file' | 'folder';
    children?: TreeNode[];
}

export function buildFileTree(filePaths: string[]): TreeNode[] {
    const root: TreeNode[] = [];

    filePaths.forEach(path => {
        const parts = path.split('/');
        let currentLevel = root;
        let currentPath = '';

        parts.forEach((part, index) => {
            currentPath += (currentPath ? '/' : '') + part;
            const isFile = index === parts.length - 1;

            let node = currentLevel.find(n => n.name === part);
            if (!node) {
                node = {
                    name: part,
                    path: currentPath,
                    type: isFile ? 'file' : 'folder',
                    children: isFile ? undefined : []
                };
                currentLevel.push(node);
            }

            if (!isFile && node.children) {
                currentLevel = node.children;
            }
        });
    });

    return sortTree(root);
}

function sortTree(nodes: TreeNode[]): TreeNode[] {
    return nodes.sort((a, b) => {
        // Folders first, then files
        if (a.type !== b.type) {
            return a.type === 'folder' ? -1 : 1;
        }
        return a.name.localeCompare(b.name);
    }).map(node => ({
        ...node,
        children: node.children ? sortTree(node.children) : undefined
    }));
}
