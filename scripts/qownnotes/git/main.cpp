// The same libgit2 calls as QOwnNotes' initRepository() and commitAll().
#include <git2.h>
#include <cstdio>
#define STEP(x) do { printf("%s", #x); fflush(stdout); auto v = (x); printf(" = %lld\n", (long long)v); fflush(stdout); } while (0)
int main(int, char **argv) {
    const char *path = argv[1];
    git_repository *repo = nullptr;
    git_index *index = nullptr;
    git_oid tree_oid, commit_oid;
    git_tree *tree = nullptr;
    git_signature *sig = nullptr;
    git_reference *ref = nullptr;
    git_commit *parent = nullptr;
    STEP(git_libgit2_init());
    STEP(git_repository_open(&repo, path));
    if (!repo) STEP(git_repository_init(&repo, path, 0));
    STEP(git_repository_index(&index, repo));
    STEP(git_index_add_all(index, nullptr, 0, nullptr, nullptr));
    STEP(git_index_write(index));
    STEP(git_index_write_tree(&tree_oid, index));
    STEP(git_tree_lookup(&tree, repo, &tree_oid));
    STEP(git_signature_now(&sig, "QOwnNotes", "noreply@qownnotes.org"));
    if (git_repository_head(&ref, repo) == 0) STEP(git_reference_peel((git_object **)&parent, ref, GIT_OBJECT_COMMIT));
#ifdef ARRAY
    const git_commit *parents[] = {parent};
    STEP(git_commit_create(&commit_oid, repo, "HEAD", sig, sig, nullptr, "QOwnNotes commit", tree, parent ? 1 : 0, parents));
#else
    STEP(git_commit_create_v(&commit_oid, repo, "HEAD", sig, sig, nullptr, "QOwnNotes commit", tree, parent ? 1 : 0, parent));
#endif
    puts("done");
}
