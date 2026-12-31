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
  standby?: boolean;
  upgraded: boolean;
  marked: boolean;
  icon: string;
  doctrine?: {
    id: string;
    rank: number;
    live: number;
    eligible: boolean;
    available: boolean;
    credits: number;
    points: number;
  }[];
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
  squads?: Named[];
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
  army?: Named[];
  wallet?: number;
  evolution?: number;
  evolutionSpent?: number;
  doctrineCosts?: [[number, number], [number, number]];
  specialties?: string[][];
  doctrines?: string[][];
  research?: {name:string; icon:string; paths:string[]; signed:boolean; wins:number; rate:number; credit:number;
    options:{name:string; desc:string; active:boolean; available:boolean; price:number; discount:number}[]}[];
  matrix?: boolean;
  bonuses: string[];
}

export type LevyCommand = (op: "queen" | "talent" | "undo" | "reset" | "upgrade" | "form" | "planet" | "will" | "seal" | "research" | "specialty", id: string) => void;
