import { useEffect, useState } from "react";
import { getUnits } from "../services/api.js";

/**
 * What it does: Loads the contents list for the selected book and keeps it in sync.
 * Parameters: subject (string), grade (number).
 * Returns: Object with units array, sourceFile, loading flag, and error message.
 */
export function useUnits(subject, grade) {
  const [units, setUnits] = useState([]);
  const [sourceFile, setSourceFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      if (!subject) {
        return;
      }
      try {
        setLoading(true);
        setError(null);
        const data = await getUnits(subject, grade);
        if (!cancelled) {
          setUnits(Array.isArray(data?.units) ? data.units : []);
          setSourceFile(data?.source_file ?? null);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || "Could not load the contents of this book.");
          setUnits([]);
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };
    load();
    return () => {
      cancelled = true;
    };
  }, [subject, grade]);

  return { units, sourceFile, loading, error };
}
