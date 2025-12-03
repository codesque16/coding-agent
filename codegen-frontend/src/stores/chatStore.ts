import { atom } from 'jotai';
import { atomWithStorage } from 'jotai/utils';

export interface FileOperation {
    action: 'create' | 'modify' | 'delete';
    path: string;
    status: 'editing' | 'edited';
}

export interface ShellCommand {
    command: string;
    output?: string;
    exitCode?: number;
    status: 'running' | 'success' | 'error';
}

export interface ToolExecution {
    tool: string;
    params: any;
    output?: string;
    status: 'running' | 'success' | 'error';
}

export interface Message {
    role: 'user' | 'assistant';
    content: string;
    type?: 'plan' | 'normal';
    fileOperations?: FileOperation[]; // Deprecated in favor of tools
    shellCommands?: ShellCommand[];   // Deprecated in favor of tools
    tools?: ToolExecution[];
}

// Persist chat messages to localStorage
export const messagesAtom = atomWithStorage<Message[]>('lovable-messages', []);
export const isGeneratingAtom = atom<boolean>(false);
