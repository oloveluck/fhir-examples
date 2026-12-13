// ValidatorBridge.java — HL7's validator (validator_cli.jar) asked one file at a time, so that a
// file it RAISES on costs that file's answer and no other's. Run from the command line over a
// folder, the validator stops at the first exception and writes nothing for any file.
//
//   javac -proc:none -cp validator_cli.jar -d OUT ValidatorBridge.java
//   java -cp validator_cli.jar:OUT ValidatorBridge ANSWERS.jsonl DIR IG [IG …]
//
// DIR holds the resources (*.json); each IG is a package file or a folder of resources, loaded
// after FHIR 4.0.1's core package. For each file, in name order, one line is written:
//   {"file": "<name without .json>", "errors": ["<message>", …]}    its error and fatal issues
//   {"file": "<name without .json>", "raised": "<the exception>"}   the validator raised
//
// What runs is what `java -jar validator_cli.jar DIR -version 4.0.1 -ig IG… -questionnaire required
// -tx n/a -allow-example-urls true` runs for a file. This program loads, calls and prints. It
// decides nothing.

import java.io.BufferedWriter;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;

import com.google.gson.Gson;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;

import org.hl7.fhir.model.core.OperationOutcome;
import org.hl7.fhir.model.utilities.formats.FhirFormat;
import org.hl7.fhir.validation.ValidationEngine;
import org.hl7.fhir.validation.service.StandAloneValidatorFetcher;
import org.hl7.fhir.validation.service.utils.QuestionnaireMode;

public class ValidatorBridge {
  public static void main(String[] args) throws Exception {
    Gson gson = new Gson();
    ValidationEngine engine = new ValidationEngine.ValidationEngineBuilder().withVersion("4.0.1").withNoTerminologyServer()
        .fromSource("hl7.fhir.r4.core#4.0.1");
    for (int i = 2; i < args.length; i++) engine.getIgLoader().loadIg(engine.getIgs(), engine.getBinaries(), args[i], false);
    // as the command line sets its engine up: its own fetcher and policy (a reference to a resource
    // that is not at hand is not an error)
    StandAloneValidatorFetcher fetcher = new StandAloneValidatorFetcher(engine.getPcm(), engine.getContext(), engine);
    engine.setFetcher(fetcher);
    engine.getContext().setLocator(fetcher);
    engine.setPolicyAdvisor(fetcher);
    engine.setQuestionnaireMode(QuestionnaireMode.REQUIRED);
    engine.setAllowExampleUrls(true);
    engine.prepare();
    File[] files = new File(args[1]).listFiles((d, n) -> n.endsWith(".json"));
    Arrays.sort(files);
    try (BufferedWriter out = Files.newBufferedWriter(Paths.get(args[0]), StandardCharsets.UTF_8)) {
      for (File f : files) {
        JsonObject answer = new JsonObject();
        answer.addProperty("file", f.getName().substring(0, f.getName().length() - 5));
        try {
          OperationOutcome oo = engine.validate(FhirFormat.JSON, new ByteArrayInputStream(Files.readAllBytes(f.toPath())), new ArrayList<String>());
          JsonArray errors = new JsonArray();
          for (OperationOutcome.OperationOutcomeIssueComponent issue : oo.getIssueList()) {
            String severity = issue.getSeverity() == null ? "" : issue.getSeverity().toCode();
            if (severity.equals("error") || severity.equals("fatal"))
              errors.add(issue.getDetails().hasText() ? issue.getDetails().getText() : issue.getDiagnostics());
          }
          answer.add("errors", errors);
        } catch (Throwable e) {
          answer.addProperty("raised", e.getClass().getSimpleName() + ": " + e.getMessage());
        }
        out.write(gson.toJson(answer));
        out.newLine();
        out.flush();
      }
    }
  }
}
