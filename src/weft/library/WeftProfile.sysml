library package WeftProfile {
	doc /* Draft. The stereotypes, trace metadata, and implementation metadata of docs/profile.md. */

	private import ScalarValues::String;

	attribute def BearerKind;
	attribute material : BearerKind;
	attribute information : BearerKind;

	metadata def Component {
		doc /* A constituent of the system under design (decision 0005). */
		:> annotatedElement : SysML::PartDefinition;
		:> annotatedElement : SysML::PartUsage;
		attribute bearer : BearerKind[1..*];
	}

	metadata def Interface {
		doc /* An interface specification, or with `individual` a realized connection (decision 0006). */
		:> annotatedElement : SysML::InterfaceDefinition;
		:> annotatedElement : SysML::PortDefinition;
		:> annotatedElement : SysML::InterfaceUsage;
		:> annotatedElement : SysML::PortUsage;
	}

	metadata def Process {
		doc /* An action definition whose performances are processes (decision 0007). */
		:> annotatedElement : SysML::ActionDefinition;
	}

	metadata def <trace> Trace {
		doc /* Marks a dependency as a trace link (decision 0013). */
		:>> annotatedElement : SysML::Dependency;
	}

	metadata def TraceLinks {
		doc /* Keys of the form kind:identifier, resolved through the project's key-kind configuration (decision 0013). */
		attribute trackedBy : String[0..*];
		attribute implementedBy : String[0..*];
		attribute validatedBy : String[0..*];
		attribute decidedBy : String[0..*];
	}

	enum def ImplementationKind {
		doc /* How far a requirement is built (decision 0024). */
		enum 'not-started';
		enum 'in-progress';
		enum implemented;
		enum verified;
	}

	metadata def Implementation {
		doc /* A requirement's implementation status and the usages it constrains, apart from any satisfy claim (decision 0024). */
		:> annotatedElement : SysML::RequirementUsage;
		attribute status : ImplementationKind[0..1];
		ref constrains : SysML::Usage[0..*];
	}
}
