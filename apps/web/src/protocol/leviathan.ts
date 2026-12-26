interface Named {
  id: string;
  name: string;
  desc: string;
}

export interface BroodMother extends Named {
  unlocked: boolean;
  quality: string;
  onSale: boolean;
  price: number;
  first?: string;
  enhanced: string;
  ultimate: string;
  active: boolean;
  upgraded: boolean;
  marked: boolean;
  icon: string;
}

export interface Mutation extends Named {
  icon: string;
  branch: number;
  tier: number;
  rank: number;
  max: number;
  requires: number;
  canLearn: boolean;
  canUndo: boolean;
}

export interface QueenForm extends Named {
  icon: string;
  active: boolean;
  available: boolean;
  requirement: string;
}

export interface DominionPlanet {
  id: string;
  name: string;
  kind: string;
  options: Named[];
  genes: Named[];
}

export interface LeviathanFrame {
  level: number;
  power: number;
  title: string;
  threat: string;
  points: number;
  slots: number;
  reset: boolean;
  ultimateLimit: number;
  revision: number;
  will: number;
  hasSeal: boolean;
  next: string;
  queens: BroodMother[];
  talents: Mutation[];
  forms: QueenForm[];
  genes: {name: string; desc: string}[];
  planets: {name: string; kind: string; choice: string; desc: string}[];
  pending: DominionPlanet[];
  bonuses: string[];
}

export type LevyCommand = (op: "queen" | "talent" | "undo" | "reset" | "upgrade" | "form" | "planet" | "will" | "seal", id: string) => void;
