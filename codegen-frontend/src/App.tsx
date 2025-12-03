import { Panel, PanelGroup, PanelResizeHandle } from 'react-resizable-panels';
import { ChatPanel } from './components/chat/ChatPanel';
import { FileTree } from './components/editor/FileTree';
import { CodeEditor } from './components/editor/CodeEditor';
import { PreviewPane } from './components/preview/PreviewPane';

function App() {
    return (
        <div className="h-screen w-screen bg-background text-foreground overflow-hidden flex flex-col font-sans">
            <header className="h-14 border-b border-border flex items-center px-4 bg-sidebar/50 backdrop-blur-sm z-10">
                <div className="font-bold text-lg bg-gradient-to-r from-blue-400 to-purple-500 bg-clip-text text-transparent flex items-center gap-2">
                    <span className="text-2xl">⚡</span> AI CodeGen
                </div>
            </header>

            <div className="flex-1 overflow-hidden">
                <PanelGroup direction="horizontal">
                    {/* Sidebar: Chat & Files */}
                    <Panel defaultSize={25} minSize={20} className="bg-sidebar border-r border-border">
                        <PanelGroup direction="vertical">
                            <Panel defaultSize={60} minSize={30}>
                                <ChatPanel />
                            </Panel>
                            <PanelResizeHandle className="h-px bg-border hover:bg-accent/50 transition-colors" />
                            <Panel defaultSize={40} minSize={20}>
                                <FileTree />
                            </Panel>
                        </PanelGroup>
                    </Panel>

                    <PanelResizeHandle className="w-px bg-border hover:bg-accent/50 transition-colors" />

                    {/* Main Content: Editor & Preview */}
                    <Panel defaultSize={75}>
                        <PanelGroup direction="horizontal">
                            <Panel defaultSize={50} minSize={20}>
                                <CodeEditor />
                            </Panel>
                            <PanelResizeHandle className="w-px bg-border hover:bg-accent/50 transition-colors" />
                            <Panel defaultSize={50} minSize={20}>
                                <PreviewPane />
                            </Panel>
                        </PanelGroup>
                    </Panel>
                </PanelGroup>
            </div>
        </div>
    );
}

export default App;
