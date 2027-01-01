import { ChipGroup } from "@rbe/orgme-ui";
import type { RefObject } from "react";
import type { Translate } from "../language";
import {
  FILE_KINDS,
  type ListFilter,
  PART_SIZES,
  kindFilter,
} from "./listChoice";

/** The most characters that the API takes in a search. */
const MAX_NAME_CHARS = 200;

/** The type, the search by name, and the number of files at once. */
export function FilterBar({
  filter,
  onFilter,
  part,
  onPart,
  searchField,
  t,
}: {
  filter: ListFilter;
  onFilter: (filter: ListFilter) => void;
  part: number;
  onPart: (part: number) => void;
  searchField: RefObject<HTMLInputElement | null>;
  t: Translate;
}) {
  return (
    <div className="reelbox-filter" role="search">
      <div className="reelbox-row">
        <label className="reelbox-grow">
          {t("nameFilter")}
          <input
            ref={searchField}
            type="search"
            value={filter.name}
            maxLength={MAX_NAME_CHARS}
            onChange={(event) =>
              onFilter({ ...filter, name: event.target.value })
            }
          />
        </label>
        <label>
          {t("partSize")}{" "}
          <select
            value={part}
            onChange={(event) => onPart(Number(event.target.value))}
          >
            {PART_SIZES.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
        </label>
      </div>
      <ChipGroup
        label={t("typeFilter")}
        allLabel={t("everyType")}
        options={FILE_KINDS.map((kind) => ({
          value: kind,
          label: t(`kindFilter_${kind}`),
        }))}
        value={filter.kind}
        onChange={(value) => onFilter({ ...filter, kind: kindFilter(value) })}
      />
    </div>
  );
}
