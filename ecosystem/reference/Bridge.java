// Bridge.java -- a bridge to org.opencds.cqf.fhir:cqf-fhir-cr 4.17.0 that only CALLS and PRINTS.
//
// One JSON command per line on standard input; one JSON line per command on standard output:
//
//   {"ok": <the FHIR resource the engine answered, as HAPI's JSON parser wrote it>}
//   {"error": {"class": "...", "message": "...", "causes": [{"class": "...", "message": "..."} ...]}}
//
// A command's "id" (any JSON value) is echoed first when given; "timing": true adds "ms" (the whole
// command, loading included), "callMs" and "callUs" (the engine call alone, in milliseconds and
// microseconds).  Nothing else is printed on
// standard output: System.out is pointed at standard error before any library is touched, so what
// the engine or its logger prints never reaches the answers.
//
// What the bridge does NOT do: decide, repair, retry, default a missing input, or read an answer.
// An exception of the engine is printed as it was thrown.  Note that some of the engine's
// processors catch their own failures and ANSWER them (Library evaluate answers a Parameters whose
// one part is named "evaluation error" and holds an OperationOutcome; $populate and $apply attach
// OperationOutcomes as contained resources): those arrive under "ok", because they are the
// engine's answer.
//
// A command:
//
//   {"op": <operation>, "repository": [<source> ...], ...the operation's own inputs...}
//
// A <source> is loaded into ONE org.opencds.cqf.fhir.utility.repository.InMemoryFhirRepository
// (FHIR R4) with IRepository.update(resource), in the order given (a later resource of the same
// type and id replaces an earlier one, as update does):
//
//   "dir"                         a directory: an NPM package (it, or its child "package", holds
//                                 package.json): every *.json of it and of its example/ folder;
//                                 otherwise every *.json directly in it
//   "file.tgz"                    an NPM package archive: package/*.json and package/example/*.json
//   "file.json"                   one resource (a Bundle is loaded as a Bundle)
//   {"package": p, "examples": false}   as a directory or archive, without example/
//   {"bundle": "file.json"}       each entry.resource of a Bundle file
//   {"resource": {...}}           one resource given in the command
//
// In place of "repository" a command may give "ig": "<directory>": the engine's own directory-backed
// repository, org.opencds.cqf.fhir.utility.repository.ig.IgRepository(FhirContext, Path), over a
// project laid out as its tooling writes one (input/resources/<type>/, input/tests/, input/cql/,
// input/vocabulary/): what the engine's own tests run over.  The bridge then loads nothing itself.
//
// "settings": {...} sets the engine's own switches by their enum names; a switch not named keeps
// the engine's default (org.opencds.cqf.fhir.cql.EvaluationSettings.getDefault()):
//   searchParameterMode       RetrieveSettings.SEARCH_FILTER_MODE       AUTO | USE_SEARCH_PARAMETERS | FILTER_IN_MEMORY
//   terminologyParameterMode  RetrieveSettings.TERMINOLOGY_FILTER_MODE  AUTO | USE_VALUE_SET_URL | USE_INLINE_CODES | FILTER_IN_MEMORY
//   profileMode               RetrieveSettings.PROFILE_MODE             ENFORCED | DECLARED | OPTIONAL | TRUST | OFF
//   valuesetExpansionMode     TerminologySettings.VALUESET_EXPANSION_MODE      AUTO | USE_EXPAND_OPERATION | PERFORM_NAIVE_EXPANSION
//   valuesetMembershipMode    TerminologySettings.VALUESET_MEMBERSHIP_MODE     AUTO | USE_VALIDATE_CODE_OPERATION | USE_EXPANSION
//   codeLookupMode            TerminologySettings.CODE_LOOKUP_MODE             AUTO | USE_VALIDATE_CODE_OPERATION | USE_CODESYSTEM_URL
//   valuesetPreExpansionMode  TerminologySettings.VALUESET_PRE_EXPANSION_MODE  REQUIRE | USE_IF_PRESENT | IGNORE
// The engine's own tests run with searchParameterMode and terminologyParameterMode FILTER_IN_MEMORY
// and valuesetExpansionMode PERFORM_NAIVE_EXPANSION (TestEvaluationSettings in its tests jar).
//
// package.json, files whose name starts with a dot, and JSON files with no "resourceType" are not
// resources and are passed over; a resource HAPI's R4 parser refuses is passed over too (a package
// may hold another FHIR version's resources).  Both are counted on standard error and listed by the
// "inventory" operation.  A resource with no id is an error of the command.  Resources are read by
// HAPI's JSON parser as a HAPI server reads them by default (its lenient error handler: an element
// the R4 model lacks is dropped with a warning on standard error, not refused).
//
// "reuse": true keeps the loaded repository AND the engine's EvaluationSettings (its caches of
// compiled CQL libraries and expanded value sets) for later commands with the same "repository"
// list; the default builds both anew for every command.  The engine writes into its repository
// (measure evaluation adds a SearchParameter), so a reused repository is not the one first loaded.
//
// Operations (each is one call of the engine; the class and method are named where it is made):
//
//   library-evaluate               library, subject?, expressions?[], parameters?, dataBundle?
//   plandefinition-apply           planDefinition, subject, encounter?, practitioner?,
//                                  organization?, userType?, userLanguage?, userTaskContext?,
//                                  setting?, settingContext?, parameters?, dataBundle?, r5?
//   activitydefinition-apply       activityDefinition, subject, (the same optional inputs, no r5)
//   questionnaire-populate         questionnaire, subject?, context? (a Parameters resource whose
//                                  parameter entries are the operation's "context" entries),
//                                  dataBundle?
//   questionnaireresponse-extract  questionnaireResponse (an id, or the resource), questionnaire?
//                                  (an id, or the resource), parameters?, dataBundle?
//   measure-evaluate               measure, periodStart?, periodEnd?, reportType?, subject?,
//                                  practitioner?, lastReceivedOn?, productLine?, parameters?, zone?
//   inventory                      (the bridge's own, no engine call) what the sources hold
//
// A reference to a definition ("library", "planDefinition", "activityDefinition", "questionnaire",
// "measure") is read by its form alone: text holding "://" or beginning "urn:" is a canonical url
// (a CanonicalType), any other text an id ("Type/id" or "id"); an object is the resource itself.
// userType ... settingContext are CodeableConcepts as JSON objects.  "parameters" and "context" are
// Parameters resources, "dataBundle" a Bundle resource (or the path of a file holding one).
//
// The one conversion the bridge makes is measure-evaluate's period, because the engine takes
// java.time.ZonedDateTime: a text with a time and zone is parsed as it is; a date alone is its
// first instant (periodStart) or its last, LocalTime.MAX (periodEnd), in "zone" (default UTC) --
// what the engine's own command line does (cqf-fhir-cr-cli MeasureCommand), there in the system's
// zone.

import ca.uhn.fhir.context.FhirContext;
import ca.uhn.fhir.parser.IParser;
import ca.uhn.fhir.repository.IRepository;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.JsonPrimitive;
import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.stream.Stream;
import java.util.zip.GZIPInputStream;
import org.apache.commons.compress.archivers.tar.TarArchiveEntry;
import org.apache.commons.compress.archivers.tar.TarArchiveInputStream;
import org.hl7.fhir.instance.model.api.IBaseBundle;
import org.hl7.fhir.instance.model.api.IBaseDatatype;
import org.hl7.fhir.instance.model.api.IBaseParameters;
import org.hl7.fhir.instance.model.api.IBaseResource;
import org.hl7.fhir.instance.model.api.IIdType;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.CanonicalType;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.IdType;
import org.hl7.fhir.r4.model.Parameters;
import org.opencds.cqf.fhir.cql.EvaluationSettings;
import org.opencds.cqf.fhir.cql.engine.retrieve.RetrieveSettings;
import org.opencds.cqf.fhir.cql.engine.terminology.TerminologySettings;
import org.opencds.cqf.fhir.cr.CrSettings;
import org.opencds.cqf.fhir.cr.activitydefinition.ActivityDefinitionProcessor;
import org.opencds.cqf.fhir.cr.library.LibraryProcessor;
import org.opencds.cqf.fhir.cr.measure.MeasureEvaluationOptions;
import org.opencds.cqf.fhir.cr.measure.common.MeasurePeriodValidator;
import org.opencds.cqf.fhir.cr.measure.common.MeasureReference;
import org.opencds.cqf.fhir.cr.measure.r4.R4MultiMeasureService;
import org.opencds.cqf.fhir.cr.plandefinition.PlanDefinitionProcessor;
import org.opencds.cqf.fhir.cr.questionnaire.QuestionnaireProcessor;
import org.opencds.cqf.fhir.cr.questionnaireresponse.QuestionnaireResponseProcessor;
import org.opencds.cqf.fhir.utility.monad.Either;
import org.opencds.cqf.fhir.utility.monad.Either3;
import org.opencds.cqf.fhir.utility.monad.Eithers;
import org.opencds.cqf.fhir.utility.repository.InMemoryFhirRepository;
import org.opencds.cqf.fhir.utility.repository.ig.IgRepository;

public class Bridge {

    static final FhirContext CTX = FhirContext.forR4Cached();

    /** What a source list loaded: the repository, the engine's settings kept with it, and the count. */
    static final class Loaded {
        final InMemoryFhirRepository memory = new InMemoryFhirRepository(CTX);
        IRepository repository = memory;
        final EvaluationSettings settings = EvaluationSettings.getDefault();
        final TreeMap<String, Integer> byType = new TreeMap<>();
        final List<String> passedOver = new ArrayList<>();
        int loaded = 0;
        int replaced = 0;
        final java.util.HashSet<String> seen = new java.util.HashSet<>();
    }

    static final Map<String, Loaded> KEPT = new HashMap<>();

    public static void main(String[] args) throws IOException {
        PrintStream answers = new PrintStream(new java.io.FileOutputStream(java.io.FileDescriptor.out), true, "UTF-8");
        System.setOut(System.err);
        long started = System.nanoTime();
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        String line;
        while ((line = in.readLine()) != null) {
            if (line.isBlank()) {
                continue;
            }
            answers.println(answer(line));
            answers.flush();
        }
        System.err.printf("bridge: done after %d ms%n", (System.nanoTime() - started) / 1_000_000);
    }

    /** One command line to one answer line. */
    static String answer(String line) {
        long t0 = System.nanoTime();
        long[] call = new long[] {0L};
        String id = null;
        boolean timing = false;
        String body;
        String op = "?";
        try {
            JsonObject command = JsonParser.parseString(line).getAsJsonObject();
            if (command.has("id")) {
                id = command.get("id").toString();
            }
            timing = command.has("timing") && command.get("timing").getAsBoolean();
            op = text(command, "op");
            body = "\"ok\":" + run(op, command, call);
        } catch (Throwable e) {
            body = "\"error\":" + errorJson(e);
        }
        long ms = (System.nanoTime() - t0) / 1_000_000;
        System.err.printf("bridge: op=%s ms=%d callMs=%d%n", op, ms, call[0] / 1_000_000);
        StringBuilder out = new StringBuilder("{");
        if (id != null) {
            out.append("\"id\":").append(id).append(',');
        }
        out.append(body);
        if (timing) {
            out.append(",\"ms\":").append(ms).append(",\"callMs\":").append(call[0] / 1_000_000)
                    .append(",\"callUs\":").append(call[0] / 1_000);
        }
        return out.append('}').toString();
    }

    static String errorJson(Throwable e) {
        JsonObject error = new JsonObject();
        error.addProperty("class", e.getClass().getName());
        error.addProperty("message", e.getMessage());
        JsonArray causes = new JsonArray();
        Throwable c = e.getCause();
        int depth = 0;
        while (c != null && depth++ < 20) {
            JsonObject cause = new JsonObject();
            cause.addProperty("class", c.getClass().getName());
            cause.addProperty("message", c.getMessage());
            causes.add(cause);
            c = c.getCause();
        }
        if (causes.size() > 0) {
            error.add("causes", causes);
        }
        e.printStackTrace(System.err);
        return error.toString();
    }

    /** The operation run; the answer as JSON text. */
    static String run(String op, JsonObject c, long[] call) throws Exception {
        Loaded loaded = load(c);
        IRepository repo = loaded.repository;
        CrSettings crSettings = CrSettings.getDefault().withEvaluationSettings(loaded.settings);
        Parameters parameters = (Parameters) resource(c, "parameters");
        Bundle dataBundle = (Bundle) resource(c, "dataBundle");
        IBaseResource result;
        long t0 = System.nanoTime();
        try {
            switch (op) {
                case "inventory":
                    return inventory(loaded);

                case "library-evaluate": {
                    // cqf-fhir-cr: org.opencds.cqf.fhir.cr.library.LibraryProcessor.evaluate(
                    //   Either3 library, String subject, List<String> expression, IBaseParameters parameters,
                    //   boolean useServerData, IBaseBundle data, List prefetchData,
                    //   IRepository dataRepository, IRepository contentRepository, IRepository terminologyRepository)
                    result = new LibraryProcessor(repo, crSettings)
                            .evaluate(
                                    definition(c, "library", "Library"),
                                    optText(c, "subject"),
                                    texts(c, "expressions"),
                                    parameters,
                                    true,
                                    dataBundle,
                                    null,
                                    (IRepository) null,
                                    (IRepository) null,
                                    (IRepository) null);
                    break;
                }

                case "plandefinition-apply": {
                    // cqf-fhir-cr: org.opencds.cqf.fhir.cr.plandefinition.PlanDefinitionProcessor.apply(
                    //   Either3 planDefinition, String subject, String encounter, String practitioner,
                    //   String organization, IBaseDatatype userType, userLanguage, userTaskContext, setting,
                    //   settingContext, IBaseParameters parameters, boolean useServerData, IBaseBundle data,
                    //   List prefetchData, IRepository data, IRepository content, IRepository terminology)
                    // and, with "r5": true, applyR5(Either3, List<String> subject, ... , LibraryEngine)
                    PlanDefinitionProcessor processor = new PlanDefinitionProcessor(repo, crSettings);
                    if (c.has("r5") && c.get("r5").getAsBoolean()) {
                        result = processor.applyR5(
                                definition(c, "planDefinition", "PlanDefinition"),
                                List.of(text(c, "subject")),
                                optText(c, "encounter"),
                                optText(c, "practitioner"),
                                optText(c, "organization"),
                                concept(c, "userType"),
                                concept(c, "userLanguage"),
                                concept(c, "userTaskContext"),
                                concept(c, "setting"),
                                concept(c, "settingContext"),
                                parameters,
                                dataBundle,
                                null,
                                new org.opencds.cqf.fhir.cql.LibraryEngine(repo, crSettings.getEvaluationSettings()));
                    } else {
                        result = processor.apply(
                                definition(c, "planDefinition", "PlanDefinition"),
                                optText(c, "subject"),
                                optText(c, "encounter"),
                                optText(c, "practitioner"),
                                optText(c, "organization"),
                                concept(c, "userType"),
                                concept(c, "userLanguage"),
                                concept(c, "userTaskContext"),
                                concept(c, "setting"),
                                concept(c, "settingContext"),
                                parameters,
                                true,
                                dataBundle,
                                null,
                                (IRepository) null,
                                (IRepository) null,
                                (IRepository) null);
                    }
                    break;
                }

                case "activitydefinition-apply": {
                    // cqf-fhir-cr: org.opencds.cqf.fhir.cr.activitydefinition.ActivityDefinitionProcessor.apply(
                    //   Either3 activityDefinition, String subjectId, String encounterId, String practitionerId,
                    //   String organizationId, IBaseDatatype userType, userLanguage, userTaskContext, setting,
                    //   settingContext, IBaseParameters parameters, boolean useServerData, IBaseBundle data,
                    //   IRepository data, IRepository content, IRepository terminology)
                    result = new ActivityDefinitionProcessor(repo, crSettings)
                            .apply(
                                    definition(c, "activityDefinition", "ActivityDefinition"),
                                    optText(c, "subject"),
                                    optText(c, "encounter"),
                                    optText(c, "practitioner"),
                                    optText(c, "organization"),
                                    concept(c, "userType"),
                                    concept(c, "userLanguage"),
                                    concept(c, "userTaskContext"),
                                    concept(c, "setting"),
                                    concept(c, "settingContext"),
                                    parameters,
                                    true,
                                    dataBundle,
                                    (IRepository) null,
                                    (IRepository) null,
                                    (IRepository) null);
                    break;
                }

                case "questionnaire-populate": {
                    // cqf-fhir-cr: org.opencds.cqf.fhir.cr.questionnaire.QuestionnaireProcessor.populate(
                    //   Either3 questionnaire, String subjectId, List<? extends IBaseBackboneElement> context,
                    //   IBaseBundle data, boolean useServerData, IRepository data, IRepository content,
                    //   IRepository terminology)
                    Parameters context = (Parameters) resource(c, "context");
                    result = new QuestionnaireProcessor(repo, crSettings)
                            .populate(
                                    definition(c, "questionnaire", "Questionnaire"),
                                    optText(c, "subject"),
                                    context == null ? null : context.getParameter(),
                                    dataBundle,
                                    true,
                                    (IRepository) null,
                                    (IRepository) null,
                                    (IRepository) null);
                    break;
                }

                case "questionnaireresponse-extract": {
                    // cqf-fhir-cr: org.opencds.cqf.fhir.cr.questionnaireresponse.QuestionnaireResponseProcessor
                    //   .extract(Either<IIdType, R> questionnaireResponse, Either<IIdType, R> questionnaire,
                    //            IBaseParameters parameters, IBaseBundle data, boolean useServerData)
                    result = new QuestionnaireResponseProcessor(repo, crSettings)
                            .extract(
                                    idOrResource(c, "questionnaireResponse", "QuestionnaireResponse"),
                                    c.has("questionnaire") ? idOrResource(c, "questionnaire", "Questionnaire") : null,
                                    parameters,
                                    dataBundle,
                                    true);
                    break;
                }

                case "measure-evaluate": {
                    // cqf-fhir-cr: org.opencds.cqf.fhir.cr.measure.r4.R4MultiMeasureService (the
                    //   R4MeasureEvaluatorSingle the HAPI provider calls).evaluate(MeasureReference measure,
                    //   ZonedDateTime periodStart, ZonedDateTime periodEnd, String reportType, String subjectId,
                    //   String lastReceivedOn, Parameters parameters, String productLine, String practitioner)
                    MeasureEvaluationOptions options =
                            new MeasureEvaluationOptions().setEvaluationSettings(loaded.settings);
                    ZoneId zone = ZoneId.of(c.has("zone") ? text(c, "zone") : "UTC");
                    result = new R4MultiMeasureService(repo, options, optText(c, "serverBase"), new MeasurePeriodValidator())
                            .evaluate(
                                    measure(c),
                                    instant(optText(c, "periodStart"), zone, false),
                                    instant(optText(c, "periodEnd"), zone, true),
                                    optText(c, "reportType"),
                                    optText(c, "subject"),
                                    optText(c, "lastReceivedOn"),
                                    parameters,
                                    optText(c, "productLine"),
                                    optText(c, "practitioner"));
                    break;
                }

                default:
                    throw new IllegalArgumentException("bridge: unknown op: " + op);
            }
        } finally {
            call[0] = System.nanoTime() - t0;
        }
        if (result == null) {
            return "null";
        }
        return parser().encodeResourceToString(result);
    }

    static IParser parser() {
        return CTX.newJsonParser().setPrettyPrint(false);
    }

    // ---- the command's inputs, read as they are written ------------------------------------------

    static String text(JsonObject c, String key) {
        if (!c.has(key) || c.get(key).isJsonNull()) {
            throw new IllegalArgumentException("bridge: the command has no \"" + key + "\"");
        }
        return c.get(key).getAsString();
    }

    static String optText(JsonObject c, String key) {
        return c.has(key) && !c.get(key).isJsonNull() ? c.get(key).getAsString() : null;
    }

    static List<String> texts(JsonObject c, String key) {
        if (!c.has(key) || c.get(key).isJsonNull()) {
            return null;
        }
        List<String> all = new ArrayList<>();
        c.getAsJsonArray(key).forEach(e -> all.add(e.getAsString()));
        return all;
    }

    /** A resource given in the command (an object), or the path of a file holding it; null when absent. */
    static IBaseResource resource(JsonObject c, String key) throws IOException {
        if (!c.has(key) || c.get(key).isJsonNull()) {
            return null;
        }
        JsonElement e = c.get(key);
        String json = e.isJsonObject() ? e.toString() : Files.readString(Path.of(e.getAsString()));
        return parser().parseResource(json);
    }

    static IBaseDatatype concept(JsonObject c, String key) {
        if (!c.has(key) || c.get(key).isJsonNull()) {
            return null;
        }
        CodeableConcept concept = new CodeableConcept();
        parser().parseInto(c.get(key).toString(), concept);
        return concept;
    }

    static boolean canonical(String s) {
        return s.contains("://") || s.startsWith("urn:");
    }

    /** A definition named by canonical url, by id, or given whole. */
    static Either3<CanonicalType, IIdType, IBaseResource> definition(JsonObject c, String key, String type) {
        if (!c.has(key) || c.get(key).isJsonNull()) {
            throw new IllegalArgumentException("bridge: the command has no \"" + key + "\"");
        }
        JsonElement e = c.get(key);
        if (e.isJsonObject()) {
            return Eithers.forRight3(parser().parseResource(e.toString()));
        }
        String s = e.getAsString();
        if (canonical(s)) {
            return Eithers.forLeft3(new CanonicalType(s));
        }
        return Eithers.forMiddle3(new IdType(s.contains("/") ? s : type + "/" + s));
    }

    static Either<IIdType, IBaseResource> idOrResource(JsonObject c, String key, String type) {
        if (!c.has(key) || c.get(key).isJsonNull()) {
            throw new IllegalArgumentException("bridge: the command has no \"" + key + "\"");
        }
        JsonElement e = c.get(key);
        if (e.isJsonObject()) {
            return Eithers.forRight(parser().parseResource(e.toString()));
        }
        String s = e.getAsString();
        return Eithers.forLeft(new IdType(s.contains("/") ? s : type + "/" + s));
    }

    static MeasureReference measure(JsonObject c) {
        String s = text(c, "measure");
        if (canonical(s)) {
            return new MeasureReference.ByCanonicalUrl(s);
        }
        return new MeasureReference.ById(new IdType(s.contains("/") ? s : "Measure/" + s));
    }

    static ZonedDateTime instant(String s, ZoneId zone, boolean end) {
        if (s == null) {
            return null;
        }
        if (s.length() > 10) {
            return ZonedDateTime.parse(s, DateTimeFormatter.ISO_DATE_TIME);
        }
        LocalDate day = LocalDate.parse(s, DateTimeFormatter.ISO_LOCAL_DATE);
        return end ? day.atTime(LocalTime.MAX).atZone(zone) : day.atStartOfDay(zone);
    }

    // ---- loading the repository -------------------------------------------------------------------

    static Loaded load(JsonObject c) throws IOException {
        JsonArray sources = c.has("repository") ? c.getAsJsonArray("repository") : new JsonArray();
        boolean reuse = c.has("reuse") && c.get("reuse").getAsBoolean();
        String ig = optText(c, "ig");
        if (ig != null && sources.size() > 0) {
            throw new IllegalArgumentException("bridge: give \"repository\" or \"ig\", not both");
        }
        JsonObject settings = c.has("settings") ? c.getAsJsonObject("settings") : new JsonObject();
        String key = (ig != null ? "ig:" + ig : sources.toString()) + settings;
        if (reuse && KEPT.containsKey(key)) {
            return KEPT.get(key);
        }
        long t0 = System.nanoTime();
        Loaded loaded = new Loaded();
        configure(loaded.settings, settings);
        if (ig != null) {
            // cqf-fhir-utility: org.opencds.cqf.fhir.utility.repository.ig.IgRepository(FhirContext, Path)
            loaded.repository = new IgRepository(CTX, Path.of(ig));
            if (reuse) {
                KEPT.put(key, loaded);
            }
            return loaded;
        }
        for (JsonElement source : sources) {
            if (source.isJsonPrimitive()) {
                loadPath(loaded, source.getAsString(), true);
            } else {
                JsonObject o = source.getAsJsonObject();
                if (o.has("package")) {
                    loadPath(loaded, o.get("package").getAsString(), !o.has("examples") || o.get("examples").getAsBoolean());
                } else if (o.has("bundle")) {
                    String path = o.get("bundle").getAsString();
                    Bundle bundle = (Bundle) parser().parseResource(Files.readString(Path.of(path)));
                    for (Bundle.BundleEntryComponent entry : bundle.getEntry()) {
                        if (entry.hasResource()) {
                            put(loaded, entry.getResource(), path);
                        }
                    }
                } else if (o.has("resource")) {
                    put(loaded, parser().parseResource(o.get("resource").toString()), "(in the command)");
                } else {
                    throw new IllegalArgumentException("bridge: not a repository source: " + o);
                }
            }
        }
        System.err.printf(
                "bridge: loaded %d resources (%d replaced an earlier one, %d files passed over) in %d ms%n",
                loaded.loaded, loaded.replaced, loaded.passedOver.size(), (System.nanoTime() - t0) / 1_000_000);
        if (reuse) {
            KEPT.put(key, loaded);
        }
        return loaded;
    }

    /** The engine's switches named in the command, by enum name; nothing else is touched. */
    static void configure(EvaluationSettings s, JsonObject o) {
        for (String k : o.keySet()) {
            String v = o.get(k).getAsString();
            switch (k) {
                case "searchParameterMode":
                    s.getRetrieveSettings().setSearchParameterMode(RetrieveSettings.SEARCH_FILTER_MODE.valueOf(v));
                    break;
                case "terminologyParameterMode":
                    s.getRetrieveSettings()
                            .setTerminologyParameterMode(RetrieveSettings.TERMINOLOGY_FILTER_MODE.valueOf(v));
                    break;
                case "profileMode":
                    s.getRetrieveSettings().setProfileMode(RetrieveSettings.PROFILE_MODE.valueOf(v));
                    break;
                case "valuesetExpansionMode":
                    s.getTerminologySettings()
                            .setValuesetExpansionMode(TerminologySettings.VALUESET_EXPANSION_MODE.valueOf(v));
                    break;
                case "valuesetMembershipMode":
                    s.getTerminologySettings()
                            .setValuesetMembershipMode(TerminologySettings.VALUESET_MEMBERSHIP_MODE.valueOf(v));
                    break;
                case "codeLookupMode":
                    s.getTerminologySettings().setCodeLookupMode(TerminologySettings.CODE_LOOKUP_MODE.valueOf(v));
                    break;
                case "valuesetPreExpansionMode":
                    s.getTerminologySettings()
                            .setValuesetPreExpansionMode(TerminologySettings.VALUESET_PRE_EXPANSION_MODE.valueOf(v));
                    break;
                default:
                    throw new IllegalArgumentException("bridge: unknown setting: " + k);
            }
        }
    }

    static void loadPath(Loaded loaded, String path, boolean examples) throws IOException {
        Path p = Path.of(path);
        if (Files.isDirectory(p)) {
            Path root = Files.exists(p.resolve("package").resolve("package.json")) ? p.resolve("package") : p;
            loadDirectory(loaded, root);
            if (examples && Files.isDirectory(root.resolve("example")) && Files.exists(root.resolve("package.json"))) {
                loadDirectory(loaded, root.resolve("example"));
            }
        } else if (path.endsWith(".tgz") || path.endsWith(".tar.gz")) {
            loadArchive(loaded, p, examples);
        } else {
            loadText(loaded, Files.readString(p), path);
        }
    }

    static void loadDirectory(Loaded loaded, Path dir) throws IOException {
        List<Path> files;
        try (Stream<Path> s = Files.list(dir)) {
            files = s.filter(Files::isRegularFile).sorted().toList();
        }
        for (Path f : files) {
            String name = f.getFileName().toString();
            if (name.endsWith(".json") && !name.startsWith(".") && !name.equals("package.json")) {
                loadText(loaded, Files.readString(f), f.toString());
            }
        }
    }

    static void loadArchive(Loaded loaded, Path archive, boolean examples) throws IOException {
        try (InputStream raw = Files.newInputStream(archive);
                TarArchiveInputStream tar = new TarArchiveInputStream(new GZIPInputStream(raw))) {
            TarArchiveEntry entry;
            while ((entry = tar.getNextTarEntry()) != null) {
                if (!entry.isFile()) {
                    continue;
                }
                String name = entry.getName();
                String[] parts = name.split("/");
                boolean top = parts.length == 2 && parts[0].equals("package");
                boolean example = parts.length == 3 && parts[0].equals("package") && parts[1].equals("example");
                String base = parts[parts.length - 1];
                if (!(top || (example && examples))
                        || !base.endsWith(".json")
                        || base.startsWith(".")
                        || base.equals("package.json")) {
                    continue;
                }
                ByteArrayOutputStream bytes = new ByteArrayOutputStream();
                tar.transferTo(bytes);
                loadText(loaded, bytes.toString(StandardCharsets.UTF_8), archive + "!" + name);
            }
        }
    }

    static void loadText(Loaded loaded, String json, String from) {
        if (!json.contains("\"resourceType\"")) {
            loaded.passedOver.add(from + ": no resourceType");
            return;
        }
        IBaseResource resource;
        try {
            resource = parser().parseResource(json);
        } catch (Exception e) {
            loaded.passedOver.add(from + ": " + e.getClass().getSimpleName() + ": " + firstLine(e.getMessage()));
            return;
        }
        put(loaded, resource, from);
    }

    static String firstLine(String s) {
        if (s == null) {
            return "";
        }
        int n = s.indexOf('\n');
        return n < 0 ? s : s.substring(0, n);
    }

    static void put(Loaded loaded, IBaseResource resource, String from) {
        if (!resource.getIdElement().hasIdPart()) {
            throw new IllegalArgumentException("bridge: a " + resource.fhirType() + " with no id in " + from);
        }
        String key = resource.fhirType() + "/" + resource.getIdElement().getIdPart();
        if (!loaded.seen.add(key)) {
            loaded.replaced++;
            System.err.println("bridge: " + key + " from " + from + " replaces one loaded earlier");
        } else {
            loaded.byType.merge(resource.fhirType(), 1, Integer::sum);
        }
        // cqf-fhir-utility: InMemoryFhirRepository.update (IRepository.update(T) -> update(T, headers))
        loaded.memory.update(resource);
        loaded.loaded++;
    }

    static String inventory(Loaded loaded) {
        JsonObject o = new JsonObject();
        o.addProperty("loaded", loaded.loaded);
        o.addProperty("replaced", loaded.replaced);
        JsonObject types = new JsonObject();
        loaded.byType.forEach(types::addProperty);
        o.add("byType", types);
        JsonArray passed = new JsonArray();
        loaded.passedOver.forEach(s -> passed.add(new JsonPrimitive(s)));
        o.add("passedOver", passed);
        return o.toString();
    }
}
