export type DifficultyMode = "adventure" | "expedition" | "endless";

export interface CustomPreset {
  Name: string;
  Index: number;
  Data: Record<string, unknown>;
  Mode?: DifficultyMode;
}

export interface DifficultyDraft {
  data: Record<string, unknown>;
  values: Record<string, unknown>;
}

export interface DifficultyImport {
  items: CustomPreset[];
  added: number;
  updated: number;
  unchanged: number;
}
