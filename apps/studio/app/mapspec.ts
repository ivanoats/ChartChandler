import type {ChartChandlerMapSpecV01} from "../../../spec/mapspec";

export type ReviewedMapSpec = Omit<ChartChandlerMapSpecV01, "version" | "status" | "medium"> & {
  version:"0.2"; status:"draft"; medium:"print" | "web";
  reviewed_proposal:{version:"planned-1"; answers:Record<string, unknown>; proposal_sha256:string};
};
export type MapSpec = ChartChandlerMapSpecV01 | ReviewedMapSpec;
