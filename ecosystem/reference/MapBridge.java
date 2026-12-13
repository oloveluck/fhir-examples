// MapBridge.java — HL7's validator's StructureMap engine (validator_cli.jar) asked to transform a
// resource with a StructureMap that a guide's PACKAGE holds: the third party's answer for
// StructureMap-based extraction (the fhir repository's docs/ecosystem-alignment-plan.md, phase F).
//
//   javac -proc:none -cp validator_cli.jar -d OUT MapBridge.java
//   java -cp validator_cli.jar:OUT MapBridge PAIRS.jsonl ANSWERS.jsonl IG [IG …]
//
// Each IG is a package file or a folder of resources, loaded after FHIR 4.0.1's core package.
// PAIRS.jsonl holds one JSON object a line: {"id": "...", "map": "<a StructureMap's url>",
// "file": "<the source, a JSON file>"}. For each, in order, one line is written:
//   {"id": "...", "result": "<the result as JSON text>"}
//   {"id": "...", "error": "<the exception>"}
//
// What runs is what `java -jar validator_cli.jar FILE -transform MAP -version 4.0.1 -ig IG… -tx n/a`
// runs for a file. This program loads, calls and prints. It decides nothing.

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;

import com.google.gson.Gson;
import com.google.gson.JsonObject;

import org.hl7.fhir.model.utilities.formats.FhirFormat;
import org.hl7.fhir.validation.ValidationEngine;

public class MapBridge {
  public static void main(String[] args) throws Exception {
    Gson gson = new Gson();
    ValidationEngine engine = new ValidationEngine.ValidationEngineBuilder().withVersion("4.0.1").withNoTerminologyServer()
        .fromSource("hl7.fhir.r4.core#4.0.1");
    for (int i = 2; i < args.length; i++) engine.getIgLoader().loadIg(engine.getIgs(), engine.getBinaries(), args[i], false);
    int n = 0;
    try (BufferedReader in = Files.newBufferedReader(Paths.get(args[0]), StandardCharsets.UTF_8);
         BufferedWriter out = Files.newBufferedWriter(Paths.get(args[1]), StandardCharsets.UTF_8)) {
      String line;
      while ((line = in.readLine()) != null) {
        if (line.trim().isEmpty()) continue;
        JsonObject pair = gson.fromJson(line, JsonObject.class);
        JsonObject answer = new JsonObject();
        answer.addProperty("id", pair.get("id").getAsString());
        try {
          byte[] result = engine.transform(Files.readAllBytes(Paths.get(pair.get("file").getAsString())), FhirFormat.JSON,
                                           pair.get("map").getAsString(), FhirFormat.JSON);
          answer.addProperty("result", new String(result, StandardCharsets.UTF_8));
        } catch (Throwable e) {
          answer.addProperty("error", e.getClass().getSimpleName() + ": " + e.getMessage());
        }
        out.write(gson.toJson(answer));
        out.newLine();
        out.flush();
        n++;
      }
    }
    System.err.println(n + " pairs run");
  }
}
