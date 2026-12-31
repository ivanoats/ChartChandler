import type {ChartChandlerMapSpecV01} from "../../../spec/mapspec";
import type {ReviewedFields} from "../../../spec/v0.2/mapspec";

export type ReviewedMapSpec = Omit<ChartChandlerMapSpecV01, keyof ReviewedFields> & ReviewedFields;
export type MapSpec = ChartChandlerMapSpecV01 | ReviewedMapSpec;
