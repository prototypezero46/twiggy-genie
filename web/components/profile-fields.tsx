import { ALLERGENS, CITIES, DIETS, type Me } from "@/lib/types";

export type ProfileValues = Pick<Me, "name" | "city" | "address" | "diet" | "allergens" | "budget">;

export function readProfile(form: FormData): ProfileValues {
  const others = String(form.get("other_allergens") ?? "").split(",").map((a) => a.trim()).filter(Boolean);
  return {
    name: String(form.get("name")).trim(),
    city: String(form.get("city")),
    address: String(form.get("address")).trim(),
    diet: String(form.get("diet")) as Me["diet"],
    allergens: [...form.getAll("allergens").map(String), ...others],
    budget: form.get("budget") ? Number(form.get("budget")) : null,
  };
}

export function ProfileFields({ values }: { values?: ProfileValues }) {
  const others = values?.allergens.filter((a) => !ALLERGENS.some((known) => known.value === a)) ?? [];
  return (
    <>
      <Field label="Your name">
        <input className="field" name="name" autoComplete="name" required maxLength={80} defaultValue={values?.name} />
      </Field>
      <div className="grid gap-5 sm:grid-cols-[10rem_1fr]">
        <Field label="City">
          <select className="field" name="city" required defaultValue={values?.city ?? ""}>
            <option value="" disabled>Choose</option>
            {CITIES.map((city) => <option key={city}>{city}</option>)}
          </select>
        </Field>
        <Field label="Delivery address">
          <input className="field" name="address" autoComplete="street-address" required maxLength={300} defaultValue={values?.address} />
        </Field>
      </div>
      <fieldset>
        <legend className="mb-1.5 font-medium">What do you eat?</legend>
        <div className="flex flex-wrap gap-2">
          {DIETS.map(({ value, label }) => (
            <label key={value} className="choice">
              <input className="sr-only" type="radio" name="diet" value={value} required defaultChecked={values?.diet === value} />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend className="font-medium">Allergies</legend>
        <p className="mb-1.5 text-sm text-quiet">Genie can never add a dish that contains these.</p>
        <div className="flex flex-wrap gap-2">
          {ALLERGENS.map(({ value, label }) => (
            <label key={value} className="choice">
              <input className="sr-only" type="checkbox" name="allergens" value={value} defaultChecked={values?.allergens.includes(value)} />
              {label}
            </label>
          ))}
        </div>
        <input
          className="field mt-2" name="other_allergens" aria-label="Other allergies, separated by commas"
          placeholder="Anything else, separated by commas" maxLength={200} defaultValue={others.join(", ")}
        />
      </fieldset>
      <Field label="Usual budget per order (optional)">
        <div className="flex items-center gap-2">
          <span className="text-quiet">₹</span>
          <input className="field max-w-40" name="budget" type="number" min={1} max={100000} inputMode="numeric" defaultValue={values?.budget ?? ""} />
        </div>
      </Field>
    </>
  );
}

export function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block font-medium">{label}</span>
      {children}
    </label>
  );
}
